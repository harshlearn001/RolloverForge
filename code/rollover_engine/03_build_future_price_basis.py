
from pathlib import Path
import sys

import pandas as pd


# ============================================================
# ROLLOVERFORGE
# 03 | BUILD FUTURE PRICE AND BASIS
#
# Purpose:
#   1. Read spot prices and M_O_M.
#   2. Read original FUTSTK contracts.
#   3. Find the nearest eligible expiry for each stock.
#   4. Calculate Future Price and Basis.
#
# IMPORTANT:
#   A stock needs only ONE eligible contract for Basis.
#   Next-month and Far-month contracts are NOT required.
#
# Source files are read-only.
# Existing output is never overwritten.
# ============================================================


# ------------------------------------------------------------
# SECTION 1: PROJECT PATHS
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = PROJECT_ROOT / "data" / "November_sheet_data"

SELECTION = DATA_ROOT / "04_SELECTION"

FEATURES_DIR = DATA_ROOT / "05_ROLLOVER_FEATURES"


# Spot price and M_O_M output
SPOT_FILE = (
    FEATURES_DIR / "spot_M_o_M_20261229_CA_TEST.csv"
)

# Original NSE futures data
FO_FILE = (
    DATA_ROOT / "03_CLEAN"
    / "FO_latest_month"
    / "fo_futures_latest_20261229.csv"
)

# New output version; previous output is preserved
OUTPUT_FILE = (
    FEATURES_DIR
    / "future_price_basis_20261123_v2.csv"
)


# ------------------------------------------------------------
# SECTION 2: NORMALIZE SYMBOLS
# ------------------------------------------------------------

def normalize_symbols(series):

    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace({"": pd.NA, "NAN": pd.NA, "NONE": pd.NA})
    )


# ------------------------------------------------------------
# SECTION 3: LOAD SPOT DATA
# ------------------------------------------------------------

def load_spot_data():

    if not SPOT_FILE.is_file():
        raise FileNotFoundError(SPOT_FILE)

    spot = pd.read_csv(
        SPOT_FILE,
        dtype={"SYMBOL": "string"},
    )

    required = {
        "TRADE_DATE",
        "SYMBOL",
        "SPOT",
        "M_O_M_PCT",
    }

    missing = required - set(spot.columns)

    if missing:
        raise ValueError(
            f"Missing spot columns: {sorted(missing)}"
        )

    spot["SYMBOL"] = normalize_symbols(spot["SYMBOL"])

    spot["TRADE_DATE"] = pd.to_datetime(
        spot["TRADE_DATE"],
        errors="coerce",
    ).dt.normalize()

    dates = spot["TRADE_DATE"].dropna().unique()

    if len(dates) != 1:
        raise ValueError(
            "Expected exactly one spot trading date."
        )

    if spot["SYMBOL"].isna().any():
        raise ValueError("Blank stock symbols in spot data.")

    if spot["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate symbols in spot data.")

    spot["SPOT"] = pd.to_numeric(
        spot["SPOT"],
        errors="coerce",
    )

    spot["M_O_M_PCT"] = pd.to_numeric(
        spot["M_O_M_PCT"],
        errors="coerce",
    )

    trade_date = pd.Timestamp(dates[0])

    return spot, trade_date


# ------------------------------------------------------------
# SECTION 4: LOAD ORIGINAL FUTURES DATA
# ------------------------------------------------------------

def load_futures_data():

    if not FO_FILE.is_file():
        raise FileNotFoundError(FO_FILE)

    futures = pd.read_csv(
        FO_FILE,
        dtype={
            "INSTRUMENT": "string",
            "SYMBOL": "string",
            "EXP_DATE": "string",
        },
        low_memory=False,
    )

    required = {
        "INSTRUMENT",
        "SYMBOL",
        "EXP_DATE",
        "CLOSE_PRICE",
    }

    missing = required - set(futures.columns)

    if missing:
        raise ValueError(
            f"Missing futures columns: {sorted(missing)}"
        )

    futures["INSTRUMENT"] = normalize_symbols(
        futures["INSTRUMENT"]
    )

    futures["SYMBOL"] = normalize_symbols(
        futures["SYMBOL"]
    )

    # Keep only stock futures.
    futures = futures.loc[
        futures["INSTRUMENT"].eq("FUTSTK")
    ].copy()

    if futures.empty:
        raise ValueError("No FUTSTK records found.")

    if futures["SYMBOL"].isna().any():
        raise ValueError("Blank symbols in FUTSTK data.")

    # Convert expiry into a proper date.
    futures["EXPIRY_DATE"] = pd.to_datetime(
        futures["EXP_DATE"],
        errors="coerce",
    ).dt.normalize()

    if futures["EXPIRY_DATE"].isna().any():
        raise ValueError("Invalid futures expiry dates found.")

    # Convert closing price into a number.
    futures["CLOSE_PRICE"] = pd.to_numeric(
        futures["CLOSE_PRICE"],
        errors="coerce",
    )

    # One stock should have only one row per expiry.
    duplicate_contracts = futures.duplicated(
        subset=["SYMBOL", "EXPIRY_DATE"],
        keep=False,
    )

    if duplicate_contracts.any():

        examples = futures.loc[
            duplicate_contracts,
            ["SYMBOL", "EXPIRY_DATE"],
        ].head(10)

        raise ValueError(
            "Duplicate stock-expiry contracts found:\n"
            + examples.to_string(index=False)
        )

    return futures


# ------------------------------------------------------------
# SECTION 5: SELECT NEAREST ELIGIBLE FUTURES CONTRACT
# ------------------------------------------------------------

def select_nearest_contract(futures, trade_date):

    # Keep contracts expiring ON or AFTER the trade date.
    # This means expiry-day contracts remain eligible.
    eligible = futures.loc[
        futures["EXPIRY_DATE"].ge(trade_date)
    ].copy()

    if eligible.empty:
        raise ValueError(
            "No eligible FUTSTK contracts found."
        )

    # Sort each stock by expiry, nearest first.
    eligible = eligible.sort_values(
        ["SYMBOL", "EXPIRY_DATE"]
    )

    # Select only the nearest expiry for each stock.
    # We do NOT require a second or third expiry.
    nearest = eligible.drop_duplicates(
        subset=["SYMBOL"],
        keep="first",
    )

    nearest = nearest[
        [
            "SYMBOL",
            "EXPIRY_DATE",
            "CLOSE_PRICE",
        ]
    ].rename(
        columns={
            "EXPIRY_DATE": "NEAR_EXPIRY",
            "CLOSE_PRICE": "FUTURE_PRICE",
        }
    )

    return nearest


# ------------------------------------------------------------
# SECTION 6: MATCH SPOT WITH FUTURES
# ------------------------------------------------------------

def match_data(spot, nearest):

    result = pd.merge(
        spot,
        nearest,
        on="SYMBOL",
        how="left",
        validate="one_to_one",
    )

    result["FUTURE_PRICE"] = pd.to_numeric(
        result["FUTURE_PRICE"],
        errors="coerce",
    )

    # Record why a future price is unavailable.
    result["FUTURE_PRICE_STATUS"] = "VALID"

    no_contract = result["NEAR_EXPIRY"].isna()

    bad_close = (
        result["NEAR_EXPIRY"].notna()
        & (
            result["FUTURE_PRICE"].isna()
            | result["FUTURE_PRICE"].le(0)
        )
    )

    result.loc[
        no_contract,
        "FUTURE_PRICE_STATUS",
    ] = "NO_ELIGIBLE_CONTRACT"

    result.loc[
        bad_close,
        "FUTURE_PRICE_STATUS",
    ] = "INVALID_FUTURE_CLOSE"

    return result


# ------------------------------------------------------------
# SECTION 7: CALCULATE BASIS
# ------------------------------------------------------------

def calculate_basis(df):

    valid = (
        df["SPOT"].gt(0)
        & df["FUTURE_PRICE"].gt(0)
        & df["FUTURE_PRICE_STATUS"].eq("VALID")
    )

    # Start with missing values.
    df["BASIS"] = pd.Series(
        pd.NA,
        index=df.index,
        dtype="Float64",
    )

    # Formula:
    # BASIS = FUTURE PRICE - SPOT
    df.loc[valid, "BASIS"] = (
        df.loc[valid, "FUTURE_PRICE"]
        - df.loc[valid, "SPOT"]
    )

    df["BASIS_STATUS"] = "INVALID_SPOT"

    df.loc[
        df["FUTURE_PRICE_STATUS"].ne("VALID"),
        "BASIS_STATUS",
    ] = df["FUTURE_PRICE_STATUS"]

    df.loc[valid, "BASIS_STATUS"] = "VALID"

    return df


# ------------------------------------------------------------
# SECTION 8: VALIDATE OUTPUT
# ------------------------------------------------------------

def validate_output(df, spot):

    if len(df) != len(spot):
        raise ValueError(
            "Output record count differs from spot input."
        )

    if df["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate output symbols.")

    valid = df["BASIS_STATUS"].eq("VALID")

    if df.loc[valid, "BASIS"].isna().any():
        raise ValueError(
            "Valid basis records contain missing values."
        )

    if df.loc[~valid, "BASIS"].notna().any():
        raise ValueError(
            "Invalid records contain unexpected basis values."
        )

    expected = (
        df.loc[valid, "FUTURE_PRICE"]
        - df.loc[valid, "SPOT"]
    )

    actual = df.loc[valid, "BASIS"].astype(float)

    if not (
        (expected - actual).abs().lt(0.000001).all()
    ):
        raise ValueError("Basis formula validation failed.")


# ------------------------------------------------------------
# SECTION 9: MAIN PROGRAM
# ------------------------------------------------------------

def main():

    print("=" * 72)
    print("ROLLOVERFORGE | FUTURE PRICE AND BASIS")
    print("=" * 72)

    try:

        # Protect all existing outputs.
        if OUTPUT_FILE.exists():
            raise FileExistsError(
                f"Output already exists: {OUTPUT_FILE}"
            )

        # Step A: Load spot data.
        spot, trade_date = load_spot_data()

        # Step B: Load original NSE futures data.
        futures = load_futures_data()

        # Step C: Select the nearest expiry.
        nearest = select_nearest_contract(
            futures,
            trade_date,
        )

        # Step D: Match spot with futures.
        result = match_data(spot, nearest)

        # Step E: Calculate basis.
        result = calculate_basis(result)

        # Step F: Validate.
        validate_output(result, spot)

        # Format expiry for the CSV.
        result["NEAR_EXPIRY"] = (
            result["NEAR_EXPIRY"]
            .dt.strftime("%Y-%m-%d")
        )

        # Final report columns.
        output_columns = [
            "TRADE_DATE",
            "SYMBOL",
            "SPOT",
            "M_O_M_PCT",
            "NEAR_EXPIRY",
            "FUTURE_PRICE",
            "BASIS",
            "FUTURE_PRICE_STATUS",
            "BASIS_STATUS",
        ]

        output = result[output_columns].copy()

        # Save without touching source files.
        FEATURES_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        output.to_csv(
            OUTPUT_FILE,
            index=False,
        )

        # Display summary.
        print("\nTRADE DATE:", trade_date.date())

        print("\nSTOCKS PROCESSED:", len(output))

        print("\nFUTURE PRICE STATUS:")
        print(
            output["FUTURE_PRICE_STATUS"]
            .value_counts()
            .to_string()
        )

        print("\nBASIS STATUS:")
        print(
            output["BASIS_STATUS"]
            .value_counts()
            .to_string()
        )

        print("\nIMPORTANT STOCK CHECK:")

        sample_symbols = [
            "ASHOKLEY",
            "BAJAJ-AUTO",
            "BHARATFORG",
            "IEX",
            "IREDA",
        ]

        sample = output.loc[
            output["SYMBOL"].isin(sample_symbols)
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
