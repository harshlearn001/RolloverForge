
from pathlib import Path
import sys

import pandas as pd


# ============================================================
# ROLLOVERFORGE
# 08 | BUILD DIFF AND RANK
#
# Purpose:
#   1. Read current rollover percentage.
#   2. Read six-month average rollover.
#   3. Calculate DIFF.
#   4. Rank stocks by DIFF.
#
# Formula:
#   DIFF = CURRENT ROLLOVER - AVG ROLL 6M
#
# Ranking:
#   Highest DIFF = Rank 1.
#   Equal DIFF values receive equal ranks.
#
# Only stocks with valid current rollover and
# complete six-month average receive a rank.
#
# Export:
#   SYMBOL
#   ROLLOVER_PCT
#   AVG_ROLL_6M
#   RANK
#   DIFF
#
# Source files are read-only.
# Existing output is never overwritten.
# ============================================================


# ------------------------------------------------------------
# SECTION 1: PROJECT PATHS
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = PROJECT_ROOT / "data" / "November_sheet_data"

FEATURES_DIR = DATA_ROOT / "05_ROLLOVER_FEATURES"


# Input 1: Current November rollover
CURRENT_FILE = (
    FEATURES_DIR / "rollover_percentage_20261123.csv"
)

# Input 2: Historical six-month average rollover
AVERAGE_FILE = (
    FEATURES_DIR / "average_rollover_20261123.csv"
)

# Output
OUTPUT_FILE = (
    FEATURES_DIR / "rollover_diff_rank_20261123.csv"
)


# ------------------------------------------------------------
# SECTION 2: LOAD CURRENT ROLLOVER DATA
# ------------------------------------------------------------

def load_current_rollover():

    if not CURRENT_FILE.is_file():
        raise FileNotFoundError(
            f"Current rollover file not found: {CURRENT_FILE}"
        )

    df = pd.read_csv(
        CURRENT_FILE,
        dtype={"SYMBOL": "string"},
    )

    required = {
        "TRADE_DATE",
        "SYMBOL",
        "ROLLOVER_PCT",
        "ROLLOVER_STATUS",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Current rollover file missing columns: "
            f"{sorted(missing)}"
        )

    df["SYMBOL"] = (
        df["SYMBOL"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    df["ROLLOVER_PCT"] = pd.to_numeric(
        df["ROLLOVER_PCT"],
        errors="coerce",
    )

    if df["SYMBOL"].isna().any():
        raise ValueError(
            "Blank symbols found in current rollover file."
        )

    if df["SYMBOL"].eq("").any():
        raise ValueError(
            "Empty symbols found in current rollover file."
        )

    if df["SYMBOL"].duplicated().any():
        duplicates = (
            df.loc[df["SYMBOL"].duplicated(), "SYMBOL"]
            .tolist()
        )

        raise ValueError(
            f"Duplicate symbols in current rollover: {duplicates}"
        )

    dates = (
        pd.to_datetime(
            df["TRADE_DATE"],
            errors="coerce",
        )
        .dropna()
        .dt.normalize()
        .unique()
    )

    if len(dates) != 1:
        raise ValueError(
            "Expected exactly one current trading date."
        )

    trade_date = pd.Timestamp(dates[0])

    return df, trade_date


# ------------------------------------------------------------
# SECTION 3: LOAD SIX-MONTH AVERAGE ROLLOVER
# ------------------------------------------------------------

def load_average_rollover():

    if not AVERAGE_FILE.is_file():
        raise FileNotFoundError(
            f"Average rollover file not found: {AVERAGE_FILE}"
        )

    df = pd.read_csv(
        AVERAGE_FILE,
        dtype={"SYMBOL": "string"},
    )

    required = {
        "SYMBOL",
        "AVG_ROLL_6M",
        "AVG_ROLL_STATUS",
        "VALID_MONTH_COUNT",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Average rollover file missing columns: "
            f"{sorted(missing)}"
        )

    df["SYMBOL"] = (
        df["SYMBOL"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    df["AVG_ROLL_6M"] = pd.to_numeric(
        df["AVG_ROLL_6M"],
        errors="coerce",
    )

    df["VALID_MONTH_COUNT"] = pd.to_numeric(
        df["VALID_MONTH_COUNT"],
        errors="coerce",
    )

    if df["SYMBOL"].isna().any():
        raise ValueError(
            "Blank symbols found in average rollover file."
        )

    if df["SYMBOL"].eq("").any():
        raise ValueError(
            "Empty symbols found in average rollover file."
        )

    if df["SYMBOL"].duplicated().any():
        duplicates = (
            df.loc[df["SYMBOL"].duplicated(), "SYMBOL"]
            .tolist()
        )

        raise ValueError(
            f"Duplicate symbols in average rollover: {duplicates}"
        )

    return df


# ------------------------------------------------------------
# SECTION 4: MATCH CURRENT AND AVERAGE DATA
# ------------------------------------------------------------

def match_datasets(current, average):

    result = pd.merge(
        current[
            [
                "TRADE_DATE",
                "SYMBOL",
                "ROLLOVER_PCT",
                "ROLLOVER_STATUS",
            ]
        ],
        average[
            [
                "SYMBOL",
                "AVG_ROLL_6M",
                "AVG_ROLL_STATUS",
                "VALID_MONTH_COUNT",
            ]
        ],
        on="SYMBOL",
        how="outer",
        validate="one_to_one",
        indicator=True,
    )

    # Both datasets must represent the same stock universe.
    if not result["_merge"].eq("both").all():

        current_only = (
            result.loc[
                result["_merge"].eq("left_only"),
                "SYMBOL",
            ].tolist()
        )

        average_only = (
            result.loc[
                result["_merge"].eq("right_only"),
                "SYMBOL",
            ].tolist()
        )

        raise ValueError(
            "Current and average rollover stock universes "
            "do not match.\n"
            f"Only in current file: {current_only}\n"
            f"Only in average file: {average_only}"
        )

    result = result.drop(columns="_merge")

    return result


# ------------------------------------------------------------
# SECTION 5: CALCULATE DIFF
# ------------------------------------------------------------

def calculate_diff(df):

    # Current rollover must be valid.
    valid_current = (
        df["ROLLOVER_STATUS"].eq("VALID")
        & df["ROLLOVER_PCT"].notna()
    )

    # Average rollover must have all six valid months.
    valid_average = (
        df["AVG_ROLL_STATUS"].eq("VALID_6M")
        & df["AVG_ROLL_6M"].notna()
        & df["VALID_MONTH_COUNT"].eq(6)
    )

    valid = valid_current & valid_average

    # Start with missing DIFF.
    df["DIFF"] = pd.NA

    # Formula:
    # DIFF = Current rollover - Six-month average rollover
    df.loc[valid, "DIFF"] = (
        df.loc[valid, "ROLLOVER_PCT"]
        - df.loc[valid, "AVG_ROLL_6M"]
    )

    # Internal diagnostic status.
    # This column is NOT exported.
    df["DIFF_STATUS"] = "BOTH_UNAVAILABLE"

    df.loc[
        ~valid_current & valid_average,
        "DIFF_STATUS",
    ] = "CURRENT_ROLLOVER_UNAVAILABLE"

    df.loc[
        valid_current & ~valid_average,
        "DIFF_STATUS",
    ] = "AVG_ROLL_6M_UNAVAILABLE"

    df.loc[
        valid,
        "DIFF_STATUS",
    ] = "VALID"

    return df


# ------------------------------------------------------------
# SECTION 6: RANK BY DIFF
# ------------------------------------------------------------

def calculate_rank(df):

    # Start with blank rank values.
    df["RANK"] = pd.Series(
        pd.NA,
        index=df.index,
        dtype="Int64",
    )

    valid = df["DIFF_STATUS"].eq("VALID")

    # Highest DIFF receives Rank 1.
    #
    # method="min":
    # Two stocks tied at Rank 1 both receive Rank 1.
    # The next rank will then be Rank 3.
    ranks = (
        df.loc[valid, "DIFF"]
        .rank(
            method="min",
            ascending=False,
        )
        .astype("Int64")
    )

    df.loc[valid, "RANK"] = ranks

    return df


# ------------------------------------------------------------
# SECTION 7: VALIDATE RESULTS
# ------------------------------------------------------------

def validate_output(df, expected_count):

    if len(df) != expected_count:
        raise ValueError(
            "Output stock count is incorrect."
        )

    if df["SYMBOL"].duplicated().any():
        raise ValueError(
            "Duplicate symbols found in output."
        )

    valid = df["DIFF_STATUS"].eq("VALID")

    # Valid DIFF records must have a rank.
    if df.loc[valid, "RANK"].isna().any():
        raise ValueError(
            "Valid DIFF records contain missing ranks."
        )

    # Invalid records must not have DIFF or rank.
    if df.loc[~valid, "DIFF"].notna().any():
        raise ValueError(
            "Invalid records contain DIFF values."
        )

    if df.loc[~valid, "RANK"].notna().any():
        raise ValueError(
            "Invalid records contain ranks."
        )

    # Independently verify the DIFF formula.
    expected_diff = (
        df.loc[valid, "ROLLOVER_PCT"]
        - df.loc[valid, "AVG_ROLL_6M"]
    )

    actual_diff = df.loc[valid, "DIFF"]

    if not (
        (expected_diff - actual_diff)
        .abs()
        .lt(0.000001)
        .all()
    ):
        raise ValueError(
            "DIFF formula validation failed."
        )

    # Highest DIFF must have Rank 1.
    if valid.any():

        highest_diff = df.loc[valid, "DIFF"].max()

        top_rank = df.loc[valid, "RANK"].min()

        highest_diff_ranks = df.loc[
            valid & df["DIFF"].eq(highest_diff),
            "RANK",
        ]

        if not highest_diff_ranks.eq(top_rank).all():
            raise ValueError(
                "Ranking validation failed."
            )

        if top_rank != 1:
            raise ValueError(
                "Highest DIFF must have Rank 1."
            )


# ------------------------------------------------------------
# SECTION 8: BUILD CLEAN EXPORT
# ------------------------------------------------------------

def build_clean_output(result):

    output = result[
        [
            "SYMBOL",
            "ROLLOVER_PCT",
            "AVG_ROLL_6M",
            "RANK",
            "DIFF",
        ]
    ].copy()

    output = output.rename(
        columns={
            "ROLLOVER_PCT": "ROLLOVER",
            "AVG_ROLL_6M": "AVG. ROLL",
        }
    )

    output = output.sort_values(
        ["RANK", "SYMBOL"],
        na_position="last",
    ).reset_index(drop=True)

    return output


# ------------------------------------------------------------
# SECTION 9: DISPLAY RESULTS
# ------------------------------------------------------------

def display_results(result, output, trade_date):

    print("\nTRADE DATE:", trade_date.date())

    print("\nTOTAL STOCKS:", len(output))

    # Internal diagnostic information.
    # Read from result, NOT from the clean output.
    print("\nDIFF STATUS:")

    print(
        result["DIFF_STATUS"]
        .value_counts()
        .to_string()
    )

    print(
        "\nRANKED STOCKS:",
        result["RANK"].notna().sum(),
    )

    print("\nTOP 10 STOCKS BY DIFF:")

    top_10 = result.loc[
        result["RANK"].notna(),
        [
            "SYMBOL",
            "ROLLOVER_PCT",
            "AVG_ROLL_6M",
            "DIFF",
            "RANK",
        ],
    ].sort_values(
        ["RANK", "SYMBOL"]
    ).head(10)

    print(
        top_10.to_string(index=False)
    )

    print("\nSAMPLE STOCK CHECK:")

    sample_symbols = [
        "ASHOKLEY",
        "BAJAJ-AUTO",
        "BHARATFORG",
        "IEX",
        "INOXWIND",
        "IREDA",
    ]

    sample = output.loc[
        output["SYMBOL"].isin(sample_symbols)
    ]

    print(
        sample.to_string(index=False)
    )


# ------------------------------------------------------------
# SECTION 10: MAIN PROGRAM
# ------------------------------------------------------------

def main():

    print("=" * 72)
    print("ROLLOVERFORGE | DIFF AND RANK")
    print("=" * 72)

    try:

        # Step 1:
        # Never overwrite an existing output.
        if OUTPUT_FILE.exists():

            raise FileExistsError(
                f"Output already exists:\n{OUTPUT_FILE}\n\n"
                "Check the existing CSV before running again. "
                "This script does not overwrite files."
            )

        # Step 2:
        # Load current rollover.
        current, trade_date = load_current_rollover()

        print("\nCURRENT ROLLOVER LOADED:", len(current))

        # Step 3:
        # Load six-month average.
        average = load_average_rollover()

        print("AVERAGE ROLLOVER LOADED:", len(average))

        # Step 4:
        # Match datasets.
        result = match_datasets(
            current,
            average,
        )

        print("MATCHED STOCKS:", len(result))

        # Step 5:
        # Calculate DIFF.
        result = calculate_diff(result)

        # Step 6:
        # Calculate RANK.
        result = calculate_rank(result)

        # Step 7:
        # Validate calculations.
        validate_output(
            result,
            len(current),
        )

        print("\nCALCULATION VALIDATION: PASSED")

        # Step 8:
        # Build clean five-column export.
        output = build_clean_output(result)

        # Step 9:
        # Confirm only requested columns exist.
        expected_columns = [
            "SYMBOL",
            "ROLLOVER",
            "AVG. ROLL",
            "RANK",
            "DIFF",
        ]

        actual_columns = output.columns.tolist()

        print("\nCHECKING FINAL COLUMNS")
        print("EXPECTED:", expected_columns)
        print("ACTUAL:  ", actual_columns)

        if actual_columns != expected_columns:
            raise ValueError(
                f"Final output columns do not match.\n"
                f"Expected: {expected_columns}\n"
                f"Actual:   {actual_columns}"
            )

        # Step 10:
        # Save output.
        FEATURES_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        output.to_csv(
            OUTPUT_FILE,
            index=False,
        )

        # Step 11:
        # Display summary.
        display_results(
            result,
            output,
            trade_date,
        )

        print("\nOUTPUT SAVED:", OUTPUT_FILE)

        print("OUTPUT COLUMNS:", ", ".join(output.columns))

        print("SOURCE FILES: NOT MODIFIED")

        print("VALIDATION: PASSED")

        return 0

    except Exception as exc:

        print("\n[ERROR]", exc)

        return 1


# ------------------------------------------------------------
# SCRIPT ENTRY POINT
# ------------------------------------------------------------

if __name__ == "__main__":
    sys.exit(main())
