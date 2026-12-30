
from pathlib import Path
import sys

import pandas as pd


# ============================================================
# ROLLOVERFORGE
# 06 | BUILD ROLLOVER COST
#
# Purpose:
#   1. Read the validated current stock universe.
#   2. Read original NSE FUTSTK contracts.
#   3. Select Current and Next expiry contracts.
#   4. Calculate Rollover Cost percentage.
#
# Formula:
#   ROLLOVER COST =
#   (NEXT CLOSE - CURRENT CLOSE) / CURRENT CLOSE * 100
#
# Only Current and Next contracts are needed.
# Far month is not used in this calculation.
#
# Source files are read-only.
# Existing output is never overwritten.
# ============================================================


# ------------------------------------------------------------
# SECTION 1: PROJECT PATHS
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = PROJECT_ROOT / "data" / "November_sheet_data"

CLEAN_DIR = DATA_ROOT / "03_CLEAN"

FEATURES_DIR = DATA_ROOT / "05_ROLLOVER_FEATURES"


# Previously validated spot and current futures price
BASIS_FILE = (
    FEATURES_DIR / "future_price_basis_20261123_v2.csv"
)


# Validated current NSE futures data
FO_FILE = (
    CLEAN_DIR / "FO_latest_month"
    / "fo_futures_latest_20261229.csv"
)


# New output
OUTPUT_FILE = (
    FEATURES_DIR / "rollover_cost_20261229.csv"
)

# ------------------------------------------------------------
# SECTION 2: HELPER FUNCTIONS
# ------------------------------------------------------------

def normalize_text(series):

    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace({"": pd.NA, "NAN": pd.NA, "NONE": pd.NA})
    )


# ------------------------------------------------------------
# SECTION 3: LOAD VALIDATED CURRENT STOCK UNIVERSE
# ------------------------------------------------------------

def load_current_universe():

    if not BASIS_FILE.is_file():
        raise FileNotFoundError(BASIS_FILE)

    df = pd.read_csv(
        BASIS_FILE,
        dtype={"SYMBOL": "string"},
    )

    required = {
        "TRADE_DATE",
        "SYMBOL",
        "NEAR_EXPIRY",
        "FUTURE_PRICE",
        "BASIS_STATUS",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing basis columns: {sorted(missing)}"
        )

    df["SYMBOL"] = normalize_text(df["SYMBOL"])

    df["TRADE_DATE"] = pd.to_datetime(
        df["TRADE_DATE"],
        errors="coerce",
    ).dt.normalize()

    df["NEAR_EXPIRY"] = pd.to_datetime(
        df["NEAR_EXPIRY"],
        errors="coerce",
    ).dt.normalize()

    df["FUTURE_PRICE"] = pd.to_numeric(
        df["FUTURE_PRICE"],
        errors="coerce",
    )

    if df["SYMBOL"].isna().any():
        raise ValueError("Blank symbols in basis file.")

    if df["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate symbols in basis file.")

    if not df["BASIS_STATUS"].eq("VALID").all():
        raise ValueError(
            "Basis file contains invalid current prices."
        )

    dates = df["TRADE_DATE"].dropna().unique()

    if len(dates) != 1:
        raise ValueError(
            "Expected exactly one trading date."
        )

    trade_date = pd.Timestamp(dates[0])

    return df, trade_date


# ------------------------------------------------------------
# SECTION 4: LOAD ORIGINAL NSE FUTURES DATA
# ------------------------------------------------------------

def load_futures_data():

    if not FO_FILE.is_file():
        raise FileNotFoundError(FO_FILE)

    df = pd.read_csv(
        FO_FILE,
        low_memory=False,
        dtype={
            "INSTRUMENT": "string",
            "SYMBOL": "string",
            "EXP_DATE": "string",
        },
    )

    required = {
        "INSTRUMENT",
        "SYMBOL",
        "EXP_DATE",
        "CLOSE_PRICE",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing futures columns: {sorted(missing)}"
        )

    # Keep stock futures only.
    df["INSTRUMENT"] = normalize_text(
        df["INSTRUMENT"]
    )

    df["SYMBOL"] = normalize_text(
        df["SYMBOL"]
    )

    df = df.loc[
        df["INSTRUMENT"].eq("FUTSTK")
    ].copy()

    if df.empty:
        raise ValueError("No FUTSTK contracts found.")

    if df["SYMBOL"].isna().any():
        raise ValueError("Blank FUTSTK symbols found.")

    df["EXPIRY_DATE"] = pd.to_datetime(
        df["EXP_DATE"],
        errors="coerce",
    ).dt.normalize()

    if df["EXPIRY_DATE"].isna().any():
        raise ValueError("Invalid expiry dates found.")

    df["CLOSE_PRICE"] = pd.to_numeric(
        df["CLOSE_PRICE"],
        errors="coerce",
    )

    # One record per stock and expiry.
    duplicates = df.duplicated(
        subset=["SYMBOL", "EXPIRY_DATE"],
        keep=False,
    )

    if duplicates.any():

        examples = df.loc[
            duplicates,
            ["SYMBOL", "EXPIRY_DATE"],
        ].head(10)

        raise ValueError(
            "Duplicate futures contracts found:\n"
            + examples.to_string(index=False)
        )

    return df


# ------------------------------------------------------------
# SECTION 5: SELECT CURRENT AND NEXT EXPIRIES
# ------------------------------------------------------------

def select_two_expiries(
    futures,
    current_universe,
    trade_date,
):

    # Expiry-day contracts are eligible.
    eligible = futures.loc[
        futures["EXPIRY_DATE"].ge(trade_date)
    ].copy()

    eligible = eligible.sort_values(
        ["SYMBOL", "EXPIRY_DATE"]
    )

    records = []

    # Process only the current 218-stock universe.
    for symbol in current_universe["SYMBOL"]:

        contracts = eligible.loc[
            eligible["SYMBOL"].eq(symbol)
        ].sort_values("EXPIRY_DATE")

        row = {
            "SYMBOL": symbol,

            "CURRENT_EXPIRY": None,
            "CURRENT_CLOSE": None,

            "NEXT_EXPIRY": None,
            "NEXT_CLOSE": None,

            "PRICE_DIFFERENCE": None,
            "ROLLOVER_COST_PCT": None,

            "ROLLOVER_COST_STATUS": None,
        }

        # No current contract.
        if len(contracts) == 0:

            row["ROLLOVER_COST_STATUS"] = (
                "NO_CURRENT_EXPIRY"
            )

            records.append(row)
            continue

        # First expiry = Current month.
        current = contracts.iloc[0]

        row["CURRENT_EXPIRY"] = current["EXPIRY_DATE"]

        row["CURRENT_CLOSE"] = current["CLOSE_PRICE"]

        # Current futures closing price must be valid.
        if (
            pd.isna(current["CLOSE_PRICE"])
            or current["CLOSE_PRICE"] <= 0
        ):

            row["ROLLOVER_COST_STATUS"] = (
                "INVALID_CURRENT_CLOSE"
            )

            records.append(row)
            continue

        # Second expiry = Next month.
        if len(contracts) < 2:

            row["ROLLOVER_COST_STATUS"] = (
                "MISSING_NEXT_EXPIRY"
            )

            records.append(row)
            continue

        next_contract = contracts.iloc[1]

        row["NEXT_EXPIRY"] = (
            next_contract["EXPIRY_DATE"]
        )

        row["NEXT_CLOSE"] = (
            next_contract["CLOSE_PRICE"]
        )

        if (
            pd.isna(next_contract["CLOSE_PRICE"])
            or next_contract["CLOSE_PRICE"] <= 0
        ):

            row["ROLLOVER_COST_STATUS"] = (
                "INVALID_NEXT_CLOSE"
            )

            records.append(row)
            continue

        # Calculate the price difference.
        difference = (
            next_contract["CLOSE_PRICE"]
            - current["CLOSE_PRICE"]
        )

        # Agreed rollover cost formula.
        rollover_cost = (
            difference / current["CLOSE_PRICE"]
        ) * 100

        row["PRICE_DIFFERENCE"] = difference

        row["ROLLOVER_COST_PCT"] = rollover_cost

        row["ROLLOVER_COST_STATUS"] = "VALID"

        records.append(row)

    return pd.DataFrame(records)


# ------------------------------------------------------------
# SECTION 6: CROSS-CHECK CURRENT FUTURES PRICE
# ------------------------------------------------------------

def validate_current_price(
    result,
    current_universe,
):

    # The Current Close selected from original FO must match
    # the previously validated Future Price.
    check = result.merge(
        current_universe[
            ["SYMBOL", "NEAR_EXPIRY", "FUTURE_PRICE"]
        ],
        on="SYMBOL",
        how="left",
        validate="one_to_one",
    )

    valid_current = (
        check["CURRENT_EXPIRY"].notna()
        & check["CURRENT_CLOSE"].notna()
    )

    expiry_match = (
        check.loc[valid_current, "CURRENT_EXPIRY"]
        .eq(check.loc[valid_current, "NEAR_EXPIRY"])
    )

    if not expiry_match.all():
        raise ValueError(
            "Current expiry does not match the validated basis file."
        )

    price_difference = (
        check.loc[valid_current, "CURRENT_CLOSE"]
        - check.loc[valid_current, "FUTURE_PRICE"]
    ).abs()

    if price_difference.gt(0.01).any():
        raise ValueError(
            "Current futures close differs from validated Future Price."
        )


# ------------------------------------------------------------
# SECTION 7: VALIDATE ROLLOVER COST
# ------------------------------------------------------------

def validate_output(result, expected_count):

    if len(result) != expected_count:
        raise ValueError(
            "Output record count does not match stock universe."
        )

    if result["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate output symbols found.")

    valid = result["ROLLOVER_COST_STATUS"].eq("VALID")

    # Valid records must have a percentage.
    if result.loc[
        valid, "ROLLOVER_COST_PCT"
    ].isna().any():

        raise ValueError(
            "Valid rollover records contain missing percentages."
        )

    # Every valid percentage must be numerically reproducible.
    expected = (
        (
            result.loc[valid, "NEXT_CLOSE"]
            - result.loc[valid, "CURRENT_CLOSE"]
        )
        / result.loc[valid, "CURRENT_CLOSE"]
    ) * 100

    actual = result.loc[
        valid, "ROLLOVER_COST_PCT"
    ]

    if not (
        (expected - actual).abs().lt(0.000001).all()
    ):
        raise ValueError(
            "Rollover cost formula validation failed."
        )

    # Non-valid records must not contain a cost percentage.
    if result.loc[
        ~valid, "ROLLOVER_COST_PCT"
    ].notna().any():

        raise ValueError(
            "Non-valid records contain rollover cost percentages."
        )


# ------------------------------------------------------------
# SECTION 8: MAIN PROGRAM
# ------------------------------------------------------------

def main():

    print("=" * 72)
    print("ROLLOVERFORGE | ROLLOVER COST")
    print("=" * 72)

    try:

        # Protect existing output.
        if OUTPUT_FILE.exists():

            raise FileExistsError(
                f"Output already exists: {OUTPUT_FILE}"
            )

        # Step A: Load validated current stock list.
        current_universe, trade_date = (
            load_current_universe()
        )

        print("\nTRADE DATE:", trade_date.date())

        print(
            "CURRENT STOCK UNIVERSE:",
            len(current_universe),
        )

        # Step B: Load original NSE futures data.
        futures = load_futures_data()

        # Step C: Select Current and Next expiry.
        result = select_two_expiries(
            futures,
            current_universe,
            trade_date,
        )

        # Step D: Check selected Current price against Basis output.
        validate_current_price(
            result,
            current_universe,
        )

        # Step E: Validate cost calculation.
        validate_output(
            result,
            len(current_universe),
        )

        # Sort the result.
        result = result.sort_values(
            "SYMBOL"
        ).reset_index(drop=True)

        # Convert expiry columns to readable strings.
        for column in [
            "CURRENT_EXPIRY",
            "NEXT_EXPIRY",
        ]:

            result[column] = pd.to_datetime(
                result[column],
                errors="coerce",
            ).dt.strftime("%Y-%m-%d")

        # Step F: Save output.
        FEATURES_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        result.insert(
            0,
            "TRADE_DATE",
            trade_date.strftime("%Y-%m-%d"),
        )

        result.to_csv(
            OUTPUT_FILE,
            index=False,
        )

        # ----------------------------------------------------
        # DISPLAY SUMMARY
        # ----------------------------------------------------

        print("\nTOTAL STOCKS:", len(result))

        print("\nROLLOVER COST STATUS:")

        print(
            result["ROLLOVER_COST_STATUS"]
            .value_counts()
            .to_string()
        )

        print("\nSAMPLE RESULTS:")

        sample_symbols = [
            "ASHOKLEY",
            "BAJAJ-AUTO",
            "BHARATFORG",
            "IEX",
            "INOXWIND",
            "IREDA",
        ]

        sample = result.loc[
            result["SYMBOL"].isin(sample_symbols)
        ]

        print(
            sample.to_string(index=False)
        )

        print("\nOUTPUT SAVED:", OUTPUT_FILE)

        print("SOURCE FILES: NOT MODIFIED")

        print("VALIDATION: PASSED")

        return 0

    except Exception as exc:

        print("\n[ERROR]", exc)

        return 1


if __name__ == "__main__":
    sys.exit(main())
