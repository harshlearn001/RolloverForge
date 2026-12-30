
from pathlib import Path
import re
import sys

import pandas as pd


# ============================================================
# ROLLOVERFORGE
# 04 | BUILD ROLLOVER PERCENTAGE
#
# Purpose:
#   1. Discover the latest cleaned NSE FO futures file.
#   2. Read original FUTSTK contracts.
#   3. Find the three nearest eligible expiry contracts.
#   4. Extract Current, Next and Far month OI.
#   5. Calculate three-expiry rollover percentage.
#
# Formula:
#   ROLLOVER % = (NEXT OI + FAR OI)
#                / (CURRENT OI + NEXT OI + FAR OI) * 100
#
# Only three-expiry records receive a percentage.
# Source files are read-only.
# Existing output is never overwritten.
# Trading date is discovered dynamically.
# ============================================================


# ------------------------------------------------------------
# SECTION 1: PROJECT PATHS
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = PROJECT_ROOT / "data" / "November_sheet_data"

FO_DIR = (
    DATA_ROOT
    / "03_CLEAN"
    / "FO_latest_month"
)

FEATURES_DIR = (
    DATA_ROOT
    / "05_ROLLOVER_FEATURES"
)


# ------------------------------------------------------------
# SECTION 2: DISCOVER LATEST FO FILE
# ------------------------------------------------------------

def discover_latest_fo_file():

    if not FO_DIR.is_dir():
        raise FileNotFoundError(
            f"FO directory does not exist: {FO_DIR}"
        )

    pattern = re.compile(
        r"fo_futures_latest_(20\d{6})\.csv"
    )

    candidates = []

    for path in FO_DIR.glob("fo_futures_latest_*.csv"):

        match = pattern.fullmatch(path.name)

        if not match:
            continue

        trade_date = pd.to_datetime(
            match.group(1),
            format="%Y%m%d",
            errors="raise",
        )

        candidates.append(
            (trade_date, path)
        )

    if not candidates:
        raise FileNotFoundError(
            "No valid cleaned FO futures file found.\n"
            f"Directory: {FO_DIR}"
        )

    latest_date = max(
        date for date, _ in candidates
    )

    latest_files = [
        path
        for date, path in candidates
        if date == latest_date
    ]

    if len(latest_files) != 1:
        raise ValueError(
            "Multiple FO files found for the latest date: "
            f"{latest_date.date()}"
        )

    return latest_files[0]


def get_trade_date(path):

    # Read the date from the input filename.
    # Example: fo_futures_latest_20261229.csv

    match = re.fullmatch(
        r"fo_futures_latest_(20\d{6})\.csv",
        path.name,
    )

    if not match:
        raise ValueError(
            "Cannot identify trading date from FO filename: "
            f"{path.name}"
        )

    return pd.to_datetime(
        match.group(1),
        format="%Y%m%d",
    )


# ------------------------------------------------------------
# SECTION 3: HELPER FUNCTIONS
# ------------------------------------------------------------

def normalize_text(series):

    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace({
            "": pd.NA,
            "NAN": pd.NA,
            "NONE": pd.NA,
        })
    )


def convert_oi_to_numeric(series):

    # Remove commas if OI values contain thousands separators.

    cleaned = (
        series.astype("string")
        .str.strip()
        .str.replace(",", "", regex=False)
    )

    return pd.to_numeric(
        cleaned,
        errors="coerce",
    )


# ------------------------------------------------------------
# SECTION 4: LOAD ORIGINAL NSE FUTURES DATA
# ------------------------------------------------------------

def load_futures_data(fo_file):

    if not fo_file.is_file():
        raise FileNotFoundError(fo_file)

    df = pd.read_csv(
        fo_file,
        low_memory=False,
        dtype={
            "INSTRUMENT": "string",
            "SYMBOL": "string",
            "EXP_DATE": "string",
            "OPEN_INT*": "string",
        },
    )

    required = {
        "INSTRUMENT",
        "SYMBOL",
        "EXP_DATE",
        "OPEN_INT*",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing columns: {sorted(missing)}"
        )

    # Keep only stock futures.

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
        raise ValueError(
            "No FUTSTK records found."
        )

    if df["SYMBOL"].isna().any():
        raise ValueError(
            "Blank FUTSTK symbols found."
        )

    # Convert expiry into a date.

    df["EXPIRY_DATE"] = pd.to_datetime(
        df["EXP_DATE"],
        errors="coerce",
    ).dt.normalize()

    if df["EXPIRY_DATE"].isna().any():
        raise ValueError(
            "Invalid futures expiry dates found."
        )

    # Convert OI into numeric values.

    df["OPEN_INTEREST"] = convert_oi_to_numeric(
        df["OPEN_INT*"]
    )

    # One stock should have one record per expiry.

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
            "Duplicate stock-expiry contracts found:\n"
            + examples.to_string(index=False)
        )

    return df


# ------------------------------------------------------------
# SECTION 5: SELECT CURRENT, NEXT AND FAR EXPIRIES
# ------------------------------------------------------------

def select_three_expiries(df, trade_date):

    # Keep contracts expiring on or after trade date.
    # Expiry-day contracts remain eligible.

    eligible = df.loc[
        df["EXPIRY_DATE"].ge(trade_date)
    ].copy()

    if eligible.empty:
        raise ValueError(
            "No eligible futures contracts found."
        )

    # Sort each stock by expiry date, nearest first.

    eligible = eligible.sort_values(
        ["SYMBOL", "EXPIRY_DATE"]
    )

    output_rows = []

    # Process one stock at a time.

    for symbol, group in eligible.groupby("SYMBOL"):

        contracts = group.to_dict("records")

        # Create one output record per stock.

        row = {
            "TRADE_DATE": trade_date.strftime("%Y-%m-%d"),
            "SYMBOL": symbol,
            "ELIGIBLE_EXPIRY_COUNT": len(contracts),

            "CURRENT_EXPIRY": None,
            "CURRENT_OI": None,

            "NEXT_EXPIRY": None,
            "NEXT_OI": None,

            "FAR_EXPIRY": None,
            "FAR_OI": None,

            "TOTAL_OI": None,
            "ROLLOVER_PCT": None,
            "ROLLOVER_STATUS": None,
        }

        # First expiry = Current month

        if len(contracts) >= 1:

            row["CURRENT_EXPIRY"] = (
                contracts[0]["EXPIRY_DATE"].strftime(
                    "%Y-%m-%d"
                )
            )

            row["CURRENT_OI"] = (
                contracts[0]["OPEN_INTEREST"]
            )

        # Second expiry = Next month

        if len(contracts) >= 2:

            row["NEXT_EXPIRY"] = (
                contracts[1]["EXPIRY_DATE"].strftime(
                    "%Y-%m-%d"
                )
            )

            row["NEXT_OI"] = (
                contracts[1]["OPEN_INTEREST"]
            )

        # Third expiry = Far month

        if len(contracts) >= 3:

            row["FAR_EXPIRY"] = (
                contracts[2]["EXPIRY_DATE"].strftime(
                    "%Y-%m-%d"
                )
            )

            row["FAR_OI"] = (
                contracts[2]["OPEN_INTEREST"]
            )

        output_rows.append(row)

    return pd.DataFrame(output_rows)


# ------------------------------------------------------------
# SECTION 6: CALCULATE THREE-EXPIRY ROLLOVER
# ------------------------------------------------------------

def calculate_rollover(df):

    # Convert all three OI columns to numeric.

    oi_columns = [
        "CURRENT_OI",
        "NEXT_OI",
        "FAR_OI",
    ]

    for column in oi_columns:

        df[column] = pd.to_numeric(
            df[column],
            errors="coerce",
        )

    # Start with blank calculation results.

    df["TOTAL_OI"] = pd.NA

    df["ROLLOVER_PCT"] = pd.NA

    df["ROLLOVER_STATUS"] = "INSUFFICIENT_EXPIRIES"

    # Only stocks with at least three eligible expiry contracts
    # can use our agreed three-expiry formula.

    enough_expiries = (
        df["ELIGIBLE_EXPIRY_COUNT"].ge(3)
    )

    # All three OI values must exist and be non-negative.

    valid_oi = (
        df["CURRENT_OI"].notna()
        & df["NEXT_OI"].notna()
        & df["FAR_OI"].notna()
        & df["CURRENT_OI"].ge(0)
        & df["NEXT_OI"].ge(0)
        & df["FAR_OI"].ge(0)
    )

    candidates = enough_expiries & valid_oi

    # Add OI from all three expiry contracts.

    df.loc[candidates, "TOTAL_OI"] = (
        df.loc[candidates, "CURRENT_OI"]
        + df.loc[candidates, "NEXT_OI"]
        + df.loc[candidates, "FAR_OI"]
    )

    # Denominator must be greater than zero.

    valid_total = (
        candidates
        & df["TOTAL_OI"].gt(0)
    )

    # Apply the agreed rollover formula.

    df.loc[valid_total, "ROLLOVER_PCT"] = (
        (
            df.loc[valid_total, "NEXT_OI"]
            + df.loc[valid_total, "FAR_OI"]
        )
        / df.loc[valid_total, "TOTAL_OI"]
    ) * 100

    df.loc[
        valid_total,
        "ROLLOVER_STATUS",
    ] = "VALID"

    # Three expiries exist, but OI is missing or negative.

    invalid_oi = enough_expiries & ~valid_oi

    df.loc[
        invalid_oi,
        "ROLLOVER_STATUS",
    ] = "INVALID_OI"

    # Three expiries exist, but their combined OI is zero.

    zero_total = (
        candidates
        & df["TOTAL_OI"].eq(0)
    )

    df.loc[
        zero_total,
        "ROLLOVER_STATUS",
    ] = "ZERO_TOTAL_OI"

    return df


# ------------------------------------------------------------
# SECTION 7: VALIDATE RESULTS
# ------------------------------------------------------------

def validate_output(df, expected_symbols):

    if df.empty:
        raise ValueError(
            "No rollover records produced."
        )

    if len(df) != expected_symbols:
        raise ValueError(
            f"Expected {expected_symbols} stocks, "
            f"found {len(df)}."
        )

    if df["SYMBOL"].duplicated().any():
        raise ValueError(
            "Duplicate output symbols found."
        )

    valid = df["ROLLOVER_STATUS"].eq("VALID")

    # Valid records must have a rollover percentage.

    if df.loc[
        valid,
        "ROLLOVER_PCT",
    ].isna().any():

        raise ValueError(
            "Valid records contain missing rollover percentage."
        )

    # All percentages must be between 0 and 100.

    if not df.loc[
        valid,
        "ROLLOVER_PCT",
    ].between(0, 100).all():

        raise ValueError(
            "Rollover percentage outside 0-100."
        )

    # Incomplete or invalid records must not have percentages.

    if df.loc[
        ~valid,
        "ROLLOVER_PCT",
    ].notna().any():

        raise ValueError(
            "Non-valid records contain rollover percentages."
        )

    # Recalculate independently and compare.

    expected = (
        (
            df.loc[valid, "NEXT_OI"]
            + df.loc[valid, "FAR_OI"]
        )
        / df.loc[valid, "TOTAL_OI"]
    ) * 100

    actual = df.loc[
        valid,
        "ROLLOVER_PCT",
    ]

    if not (
        (expected - actual).abs().lt(0.000001).all()
    ):
        raise ValueError(
            "Rollover formula validation failed."
        )


# ------------------------------------------------------------
# SECTION 8: MAIN PROGRAM
# ------------------------------------------------------------

def main():

    print("=" * 72)
    print("ROLLOVERFORGE | ROLLOVER PERCENTAGE")
    print("=" * 72)

    try:

        # Step A: Discover latest cleaned FO file.

        fo_file = discover_latest_fo_file()

        # Step B: Get trading date from filename.

        trade_date = get_trade_date(fo_file)

        # Step C: Create date-specific output filename.

        output_file = (
            FEATURES_DIR
            / f"rollover_percentage_{trade_date:%Y%m%d}.csv"
        )

        # Never overwrite an existing result.

        if output_file.exists():
            raise FileExistsError(
                f"Output already exists: {output_file}"
            )

        print("\nINPUT FILE:", fo_file)

        # Step D: Read original NSE futures data.

        futures = load_futures_data(fo_file)

        # Step E: Select three expiry contracts per stock.

        result = select_three_expiries(
            futures,
            trade_date,
        )

        # Remember the expected number of stocks.

        expected_symbols = result["SYMBOL"].nunique()

        # Step F: Calculate rollover percentage.

        result = calculate_rollover(result)

        # Step G: Validate.

        validate_output(
            result,
            expected_symbols,
        )

        # Sort by stock symbol.

        result = result.sort_values(
            "SYMBOL"
        ).reset_index(drop=True)

        # Save output.

        FEATURES_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        result.to_csv(
            output_file,
            index=False,
        )

        # ----------------------------------------------------
        # DISPLAY RESULTS
        # ----------------------------------------------------

        print("\nTRADE DATE:", trade_date.date())

        print("\nTOTAL STOCKS:", len(result))

        print("\nEXPIRY COUNT DISTRIBUTION:")

        print(
            result["ELIGIBLE_EXPIRY_COUNT"]
            .value_counts()
            .sort_index()
            .to_string()
        )

        print("\nROLLOVER STATUS:")

        print(
            result["ROLLOVER_STATUS"]
            .value_counts()
            .to_string()
        )

        print("\nSAMPLE ROLLOVER RESULTS:")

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

        print("\nOUTPUT SAVED:", output_file)

        print("SOURCE FILES: NOT MODIFIED")

        print("VALIDATION: PASSED")

        return 0

    except Exception as exc:

        print("\n[ERROR]", exc)

        return 1


if __name__ == "__main__":
    sys.exit(main())
