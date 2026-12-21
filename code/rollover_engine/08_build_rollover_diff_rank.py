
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

# New output
OUTPUT_FILE = (
    FEATURES_DIR / "rollover_diff_rank_20261123.csv"
)


# ------------------------------------------------------------
# SECTION 2: LOAD CURRENT ROLLOVER DATA
# ------------------------------------------------------------

def load_current_rollover():

    if not CURRENT_FILE.is_file():
        raise FileNotFoundError(CURRENT_FILE)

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
            f"Current rollover file missing: {sorted(missing)}"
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
        raise ValueError("Blank symbols in current rollover.")

    if df["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate symbols in current rollover.")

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

    return df, pd.Timestamp(dates[0])


# ------------------------------------------------------------
# SECTION 3: LOAD SIX-MONTH AVERAGE ROLLOVER
# ------------------------------------------------------------

def load_average_rollover():

    if not AVERAGE_FILE.is_file():
        raise FileNotFoundError(AVERAGE_FILE)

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
            f"Average rollover file missing: {sorted(missing)}"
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

    if df["SYMBOL"].isna().any():
        raise ValueError("Blank symbols in average rollover.")

    if df["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate symbols in average rollover.")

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

        raise ValueError(
            "Current and average rollover stock universes do not match."
        )

    result = result.drop(columns="_merge")

    return result


# ------------------------------------------------------------
# SECTION 5: CALCULATE DIFF
# ------------------------------------------------------------

def calculate_diff(df):

    # A DIFF is valid only when both current rollover
    # and the complete six-month average are available.
    valid_current = (
        df["ROLLOVER_STATUS"].eq("VALID")
        & df["ROLLOVER_PCT"].notna()
    )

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

    # Explain why a DIFF is unavailable.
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

    # Highest DIFF gets Rank 1.
    #
    # method="min":
    # If two stocks tie for Rank 1,
    # both receive Rank 1 and the next rank is 3.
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
        raise ValueError("Duplicate output symbols.")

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
        raise ValueError("DIFF formula validation failed.")

    # Highest DIFF must have Rank 1.
    if len(ranks := df.loc[valid, "DIFF"]) > 0:

        highest = ranks.max()
        top_rank = df.loc[valid, "RANK"].min()

        if not df.loc[
            valid & df["DIFF"].eq(highest),
            "RANK",
        ].eq(top_rank).all():

            raise ValueError("Ranking validation failed.")

        if top_rank != 1:
            raise ValueError("Highest DIFF must have Rank 1.")


# ------------------------------------------------------------
# SECTION 8: MAIN PROGRAM
# ------------------------------------------------------------

def main():

    print("=" * 72)
    print("ROLLOVERFORGE | DIFF AND RANK")
    print("=" * 72)

    try:

        # Never overwrite an existing output.
        if OUTPUT_FILE.exists():

            raise FileExistsError(
                f"Output already exists: {OUTPUT_FILE}"
            )

        # Step A: Load current rollover.
        current, trade_date = (
            load_current_rollover()
        )

        # Step B: Load six-month historical average.
        average = load_average_rollover()

        # Step C: Match the two datasets.
        result = match_datasets(
            current,
            average,
        )

        # Step D: Calculate DIFF.
        result = calculate_diff(result)

        # Step E: Calculate RANK.
        result = calculate_rank(result)

        # Step F: Validate.
        validate_output(
            result,
            len(current),
        )

        # Sort by rank, then symbol.
        result = result.sort_values(
            ["RANK", "SYMBOL"],
            na_position="last",
        ).reset_index(drop=True)

        # Final report columns.
        output_columns = [
            "TRADE_DATE",
            "SYMBOL",
            "ROLLOVER_PCT",
            "AVG_ROLL_6M",
            "VALID_MONTH_COUNT",
            "DIFF",
            "RANK",
            "ROLLOVER_STATUS",
            "AVG_ROLL_STATUS",
            "DIFF_STATUS",
        ]

        output = result[output_columns].copy()

        # Save the output.
        FEATURES_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        output.to_csv(
            OUTPUT_FILE,
            index=False,
        )

        # ----------------------------------------------------
        # DISPLAY RESULTS
        # ----------------------------------------------------

        print("\nTRADE DATE:", trade_date.date())

        print("\nTOTAL STOCKS:", len(output))

        print("\nDIFF STATUS:")

        print(
            output["DIFF_STATUS"]
            .value_counts()
            .to_string()
        )

        print("\nRANKED STOCKS:", output["RANK"].notna().sum())

        print("\nTOP 10 STOCKS BY DIFF:")

        print(
            output.loc[
                output["RANK"].notna(),
                [
                    "SYMBOL",
                    "ROLLOVER_PCT",
                    "AVG_ROLL_6M",
                    "DIFF",
                    "RANK",
                ],
            ]
            .head(10)
            .to_string(index=False)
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

        print("\nOUTPUT SAVED:", OUTPUT_FILE)

        print("SOURCE FILES: NOT MODIFIED")

        print("VALIDATION: PASSED")

        return 0

    except Exception as exc:

        print("\n[ERROR]", exc)

        return 1


if __name__ == "__main__":
    sys.exit(main())
