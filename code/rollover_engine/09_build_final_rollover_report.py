
from pathlib import Path
import sys

import pandas as pd


# ============================================================
# ROLLOVERFORGE
# 09 | BUILD FINAL ROLLOVER REPORT
#
# Purpose:
#   Combine all previously validated calculations.
#
# No new financial calculations are performed here.
# This module only matches and combines existing results.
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


# ------------------------------------------------------------
# SECTION 2: INPUT FILES
# ------------------------------------------------------------

SPOT_FILE = FEATURES_DIR / "spot_M_o_M_20261123.csv"

BASIS_FILE = FEATURES_DIR / "future_price_basis_20261123_v2.csv"

ROLLOVER_FILE = FEATURES_DIR / "rollover_percentage_20261123.csv"

AVG_ROLLOVER_FILE = FEATURES_DIR / "average_rollover_20261123.csv"

COST_FILE = FEATURES_DIR / "rollover_cost_20261123.csv"

AVG_COST_FILE = FEATURES_DIR / "average_rollover_cost_20261123.csv"

DIFF_RANK_FILE = FEATURES_DIR / "rollover_diff_rank_20261123.csv"


# Final output
OUTPUT_FILE = FEATURES_DIR / "01_final_rollover_report_20261123.csv"


# ------------------------------------------------------------
# SECTION 3: COMMON FILE READER
# ------------------------------------------------------------

def read_source(path, required_columns):

    if not path.is_file():
        raise FileNotFoundError(path)

    df = pd.read_csv(
        path,
        low_memory=False,
        dtype={"SYMBOL": "string"},
    )

    missing = set(required_columns) - set(df.columns)

    if missing:
        raise ValueError(
            f"{path.name}: missing columns {sorted(missing)}"
        )

    # Standardize stock symbols.
    df["SYMBOL"] = (
        df["SYMBOL"]
        .str.strip()
        .str.upper()
    )

    if df["SYMBOL"].isna().any():
        raise ValueError(
            f"{path.name}: blank stock symbols."
        )

    if df["SYMBOL"].duplicated().any():
        raise ValueError(
            f"{path.name}: duplicate stock symbols."
        )

    return df


# ------------------------------------------------------------
# SECTION 4: LOAD SPOT AND M_O_M
# ------------------------------------------------------------

def load_spot():

    df = read_source(
        SPOT_FILE,
        [
            "TRADE_DATE",
            "SYMBOL",
            "SPOT",
            "M_O_M_PCT",
            "CALC_STATUS",
        ],
    )

    df = df[
        [
            "TRADE_DATE",
            "SYMBOL",
            "SPOT",
            "M_O_M_PCT",
            "CALC_STATUS",
        ]
    ].rename(
        columns={
            "M_O_M_PCT": "M_O_M",
            "CALC_STATUS": "MOM_STATUS",
        }
    )

    return df


# ------------------------------------------------------------
# SECTION 5: LOAD FUTURE PRICE AND BASIS
# ------------------------------------------------------------

def load_basis():

    df = read_source(
        BASIS_FILE,
        [
            "TRADE_DATE",
            "SYMBOL",
            "SPOT",
            "FUTURE_PRICE",
            "BASIS",
            "BASIS_STATUS",
        ],
    )

    df = df[
        [
            "TRADE_DATE",
            "SYMBOL",
            "SPOT",
            "FUTURE_PRICE",
            "BASIS",
            "BASIS_STATUS",
        ]
    ].rename(
        columns={
            "TRADE_DATE": "BASIS_TRADE_DATE",
            "SPOT": "BASIS_SPOT",
        }
    )

    return df


# ------------------------------------------------------------
# SECTION 6: LOAD CURRENT ROLLOVER
# ------------------------------------------------------------

def load_rollover():

    df = read_source(
        ROLLOVER_FILE,
        [
            "TRADE_DATE",
            "SYMBOL",
            "ROLLOVER_PCT",
            "ROLLOVER_STATUS",
        ],
    )

    df = df[
        [
            "TRADE_DATE",
            "SYMBOL",
            "ROLLOVER_PCT",
            "ROLLOVER_STATUS",
        ]
    ].rename(
        columns={
            "TRADE_DATE": "ROLLOVER_TRADE_DATE",
            "ROLLOVER_PCT": "ROLLOVER_NOV_2026",
        }
    )

    return df


# ------------------------------------------------------------
# SECTION 7: LOAD AVERAGE ROLLOVER AND AUGUST VALUE
# ------------------------------------------------------------

def load_average_rollover():

    df = read_source(
        AVG_ROLLOVER_FILE,
        [
            "SYMBOL",
            "ROLLOVER_AUG_2026",
            "STATUS_AUG_2026",
            "AVG_ROLL_6M",
            "AVG_ROLL_AVAILABLE",
            "VALID_MONTH_COUNT",
            "AVG_ROLL_STATUS",
        ],
    )

    df = df[
        [
            "SYMBOL",
            "AVG_ROLL_6M",
            "AVG_ROLL_AVAILABLE",
            "VALID_MONTH_COUNT",
            "AVG_ROLL_STATUS",
            "ROLLOVER_AUG_2026",
            "STATUS_AUG_2026",
        ]
    ].rename(
        columns={
            "VALID_MONTH_COUNT": "VALID_ROLL_MONTH_COUNT",
            "STATUS_AUG_2026": "ROLLOVER_AUG_STATUS",
        }
    )

    return df


# ------------------------------------------------------------
# SECTION 8: LOAD CURRENT ROLLOVER COST
# ------------------------------------------------------------

def load_current_cost():

    df = read_source(
        COST_FILE,
        [
            "TRADE_DATE",
            "SYMBOL",
            "CURRENT_CLOSE",
            "NEXT_CLOSE",
            "ROLLOVER_COST_PCT",
            "ROLLOVER_COST_STATUS",
        ],
    )

    df = df[
        [
            "TRADE_DATE",
            "SYMBOL",
            "CURRENT_CLOSE",
            "NEXT_CLOSE",
            "ROLLOVER_COST_PCT",
            "ROLLOVER_COST_STATUS",
        ]
    ].rename(
        columns={
            "TRADE_DATE": "COST_TRADE_DATE",
            "ROLLOVER_COST_PCT": "ROLLOVER_COST_NOV_2026",
        }
    )

    return df


# ------------------------------------------------------------
# SECTION 9: LOAD AVERAGE COST AND AUGUST VALUE
# ------------------------------------------------------------

def load_average_cost():

    df = read_source(
        AVG_COST_FILE,
        [
            "SYMBOL",
            "COST_AUG_2026",
            "STATUS_AUG_2026",
            "AVG_COST_6M",
            "AVG_COST_AVAILABLE",
            "VALID_MONTH_COUNT",
            "AVG_COST_STATUS",
        ],
    )

    df = df[
        [
            "SYMBOL",
            "AVG_COST_6M",
            "AVG_COST_AVAILABLE",
            "VALID_MONTH_COUNT",
            "AVG_COST_STATUS",
            "COST_AUG_2026",
            "STATUS_AUG_2026",
        ]
    ].rename(
        columns={
            "VALID_MONTH_COUNT": "VALID_COST_MONTH_COUNT",
            "COST_AUG_2026": "ROLLOVER_COST_AUG_2026",
            "STATUS_AUG_2026": "ROLLOVER_COST_AUG_STATUS",
        }
    )

    return df


# ------------------------------------------------------------
# SECTION 10: LOAD DIFF AND RANK
# ------------------------------------------------------------

def load_diff_rank():

    df = read_source(
        DIFF_RANK_FILE,
        [
            "TRADE_DATE",
            "SYMBOL",
            "ROLLOVER_PCT",
            "AVG_ROLL_6M",
            "DIFF",
            "RANK",
            "DIFF_STATUS",
        ],
    )

    df = df[
        [
            "TRADE_DATE",
            "SYMBOL",
            "ROLLOVER_PCT",
            "AVG_ROLL_6M",
            "DIFF",
            "RANK",
            "DIFF_STATUS",
        ]
    ].rename(
        columns={
            "TRADE_DATE": "DIFF_TRADE_DATE",
            "ROLLOVER_PCT": "DIFF_ROLLOVER_CHECK",
            "AVG_ROLL_6M": "DIFF_AVERAGE_CHECK",
        }
    )

    return df


# ------------------------------------------------------------
# SECTION 11: MATCH ALL FILES
# ------------------------------------------------------------

def merge_source(base, addition, source_name):

    # Every input must contain exactly the same stock universe.
    base_symbols = set(base["SYMBOL"])

    additional_symbols = set(addition["SYMBOL"])

    if base_symbols != additional_symbols:

        missing = sorted(base_symbols - additional_symbols)

        extra = sorted(additional_symbols - base_symbols)

        raise ValueError(
            f"{source_name}: stock universe mismatch.\n"
            f"Missing: {missing[:10]}\n"
            f"Extra: {extra[:10]}"
        )

    result = base.merge(
        addition,
        on="SYMBOL",
        how="inner",
        validate="one_to_one",
    )

    return result


# ------------------------------------------------------------
# SECTION 12: VALIDATE INPUT CONSISTENCY
# ------------------------------------------------------------

def validate_consistency(df):

    # All current-month datasets must have the same trade date.
    date_columns = [
        "TRADE_DATE",
        "BASIS_TRADE_DATE",
        "ROLLOVER_TRADE_DATE",
        "COST_TRADE_DATE",
        "DIFF_TRADE_DATE",
    ]

    expected_date = pd.to_datetime(
        df["TRADE_DATE"],
        errors="coerce",
    ).dt.normalize()

    for column in date_columns[1:]:

        actual_date = pd.to_datetime(
            df[column],
            errors="coerce",
        ).dt.normalize()

        if not expected_date.equals(actual_date):
            raise ValueError(
                f"Trading date mismatch in {column}."
            )

    # Check spot price against the Basis module.
    spot_difference = (
        pd.to_numeric(df["SPOT"], errors="coerce")
        - pd.to_numeric(df["BASIS_SPOT"], errors="coerce")
    ).abs()

    if spot_difference.isna().any() or spot_difference.gt(0.01).any():
        raise ValueError(
            "Spot price does not match Basis output."
        )

    # Check Future Price against current futures close.
    future_difference = (
        pd.to_numeric(df["FUTURE_PRICE"], errors="coerce")
        - pd.to_numeric(df["CURRENT_CLOSE"], errors="coerce")
    ).abs()

    if future_difference.isna().any() or future_difference.gt(0.01).any():
        raise ValueError(
            "Future Price does not match rollover cost input."
        )

    # Check the current rollover against the DIFF/RANK module.
    rollover_difference = (
        pd.to_numeric(
            df["ROLLOVER_NOV_2026"],
            errors="coerce",
        )
        - pd.to_numeric(
            df["DIFF_ROLLOVER_CHECK"],
            errors="coerce",
        )
    ).abs()

    if not rollover_difference.dropna().lt(0.000001).all():
        raise ValueError(
            "Current rollover mismatch in DIFF/RANK input."
        )

    # Check the six-month average against DIFF/RANK module.
    average_difference = (
        pd.to_numeric(
            df["AVG_ROLL_6M"],
            errors="coerce",
        )
        - pd.to_numeric(
            df["DIFF_AVERAGE_CHECK"],
            errors="coerce",
        )
    ).abs()

    if not average_difference.dropna().lt(0.000001).all():
        raise ValueError(
            "Average rollover mismatch in DIFF/RANK input."
        )

    # Independently verify current basis.
    valid_basis = df["BASIS_STATUS"].eq("VALID")

    expected_basis = (
        df.loc[valid_basis, "FUTURE_PRICE"]
        - df.loc[valid_basis, "SPOT"]
    )

    actual_basis = df.loc[valid_basis, "BASIS"]

    if not (
        (expected_basis - actual_basis)
        .abs()
        .lt(0.000001)
        .all()
    ):
        raise ValueError(
            "Final Basis consistency check failed."
        )

    # Independently verify current rollover cost.
    valid_cost = df["ROLLOVER_COST_STATUS"].eq("VALID")

    expected_cost = (
        (
            df.loc[valid_cost, "NEXT_CLOSE"]
            - df.loc[valid_cost, "CURRENT_CLOSE"]
        )
        / df.loc[valid_cost, "CURRENT_CLOSE"]
    ) * 100

    actual_cost = df.loc[
        valid_cost,
        "ROLLOVER_COST_NOV_2026",
    ]

    if not (
        (expected_cost - actual_cost)
        .abs()
        .lt(0.000001)
        .all()
    ):
        raise ValueError(
            "Final rollover cost consistency check failed."
        )


# ------------------------------------------------------------
# SECTION 13: BUILD FINAL REPORT
# ------------------------------------------------------------

def build_final_report():

    print("\nLoading validated calculation files...")

    # Step A: Start with spot and M_O_M.
    result = load_spot()

    original_count = len(result)

    # Step B: Add Future Price and Basis.
    result = merge_source(
        result,
        load_basis(),
        "Future Price and Basis",
    )

    # Step C: Add current November rollover.
    result = merge_source(
        result,
        load_rollover(),
        "Current Rollover",
    )

    # Step D: Add historical average rollover and August.
    result = merge_source(
        result,
        load_average_rollover(),
        "Average Rollover",
    )

    # Step E: Add current November rollover cost.
    result = merge_source(
        result,
        load_current_cost(),
        "Current Rollover Cost",
    )

    # Step F: Add average rollover cost and August.
    result = merge_source(
        result,
        load_average_cost(),
        "Average Rollover Cost",
    )

    # Step G: Add DIFF and RANK.
    result = merge_source(
        result,
        load_diff_rank(),
        "DIFF and RANK",
    )

    if len(result) != original_count:
        raise ValueError(
            "Final report row count changed during merging."
        )

    # Check all input calculations are consistent.
    validate_consistency(result)

    return result


# ------------------------------------------------------------
# SECTION 14: VALIDATE FINAL REPORT
# ------------------------------------------------------------

def validate_final_report(df):

    if len(df) != 218:
        raise ValueError(
            f"Expected 218 stocks, found {len(df)}."
        )

    if df["SYMBOL"].duplicated().any():
        raise ValueError(
            "Duplicate stocks in final report."
        )

    # Check that valid ranks have valid DIFF values.
    valid_diff = df["DIFF_STATUS"].eq("VALID")

    if df.loc[valid_diff, "RANK"].isna().any():
        raise ValueError(
            "Rank missing for valid DIFF."
        )

    if df.loc[valid_diff, "DIFF"].isna().any():
        raise ValueError(
            "DIFF missing for valid DIFF status."
        )

    # Current rollover must be within 0 to 100.
    valid_roll = df["ROLLOVER_STATUS"].eq("VALID")

    if not df.loc[
        valid_roll, "ROLLOVER_NOV_2026"
    ].between(0, 100).all():

        raise ValueError(
            "Current rollover percentage outside 0-100."
        )

    # No negative or invented rollover-cost assumptions.
    # Negative percentages are allowed because next futures
    # prices can be below current futures prices.

    print("\nFINAL VALIDATION:")

    print("Total stocks:", len(df))

    print("Valid Basis:", df["BASIS_STATUS"].eq("VALID").sum())

    print("Valid Current Rollover:", valid_roll.sum())

    print(
        "Valid Current Rollover Cost:",
        df["ROLLOVER_COST_STATUS"].eq("VALID").sum(),
    )

    print(
        "Valid Six-month Average Rollover:",
        df["AVG_ROLL_STATUS"].eq("VALID_6M").sum(),
    )

    print(
        "Valid Six-month Average Cost:",
        df["AVG_COST_STATUS"].eq("VALID_6M").sum(),
    )

    print("Valid DIFF and RANK:", valid_diff.sum())

    print("All final validation checks passed.")


# ------------------------------------------------------------
# SECTION 15: MAIN PROGRAM
# ------------------------------------------------------------

def main():

    print("=" * 72)
    print("ROLLOVERFORGE | FINAL MONTHLY ROLLOVER REPORT")
    print("=" * 72)

    try:

        if OUTPUT_FILE.exists():
            raise FileExistsError(
                f"Output already exists: {OUTPUT_FILE}"
            )

        # Build final merged dataset.
        result = build_final_report()

        # Validate final report.
        validate_final_report(result)

        # Remove temporary cross-check columns.
        result = result.drop(
            columns=[
                "BASIS_TRADE_DATE",
                "BASIS_SPOT",
                "ROLLOVER_TRADE_DATE",
                "COST_TRADE_DATE",
                "CURRENT_CLOSE",
                "NEXT_CLOSE",
                "DIFF_TRADE_DATE",
                "DIFF_ROLLOVER_CHECK",
                "DIFF_AVERAGE_CHECK",
            ]
        )

        # Arrange columns in the final report sequence.
        report_columns = [
            "SYMBOL",
            "SPOT",
            "M_O_M",
            "FUTURE_PRICE",
            "BASIS",
            "ROLLOVER_NOV_2026",
            "AVG_ROLL_6M",
            "ROLLOVER_COST_NOV_2026",
            "AVG_COST_6M",
            "RANK",
            "DIFF",
            "ROLLOVER_AUG_2026",
            "ROLLOVER_COST_AUG_2026",

            # Audit/status information
            "VALID_ROLL_MONTH_COUNT",
            "VALID_COST_MONTH_COUNT",
            "MOM_STATUS",
            "BASIS_STATUS",
            "ROLLOVER_STATUS",
            "AVG_ROLL_STATUS",
            "ROLLOVER_COST_STATUS",
            "AVG_COST_STATUS",
            "DIFF_STATUS",
            "ROLLOVER_AUG_STATUS",
            "ROLLOVER_COST_AUG_STATUS",
        ]

        output = result[report_columns].copy()

        # Sort ranked stocks first.
        output = output.sort_values(
            ["RANK", "SYMBOL"],
            na_position="last",
        ).reset_index(drop=True)

        # Save final report.
        FEATURES_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        output.to_csv(
            OUTPUT_FILE,
            index=False,
        )

        print("\nTOP 10 STOCKS:")

        print(
            output.loc[
                output["RANK"].notna(),
                [
                    "RANK",
                    "SYMBOL",
                    "SPOT",
                    "M_O_M",
                    "BASIS",
                    "ROLLOVER_NOV_2026",
                    "AVG_ROLL_6M",
                    "ROLLOVER_COST_NOV_2026",
                    "AVG_COST_6M",
                    "DIFF",
                ],
            ]
            .head(10)
            .to_string(index=False)
        )

        print("\nSPECIAL STOCK CHECK:")

        sample = output.loc[
            output["SYMBOL"].isin(
                [
                    "ASHOKLEY",
                    "BAJAJ-AUTO",
                    "BHARATFORG",
                    "IEX",
                    "INOXWIND",
                    "IREDA",
                ]
            )
        ]

        print(
            sample[
                [
                    "SYMBOL",
                    "ROLLOVER_NOV_2026",
                    "AVG_ROLL_6M",
                    "ROLLOVER_COST_NOV_2026",
                    "AVG_COST_6M",
                    "ROLLOVER_AUG_2026",
                    "ROLLOVER_COST_AUG_2026",
                    "RANK",
                    "DIFF",
                ]
            ].to_string(index=False)
        )

        print("\nFINAL REPORT SAVED:", OUTPUT_FILE)

        print("TOTAL ROWS:", len(output))

        print("SOURCE FILES: NOT MODIFIED")

        print("FINAL REPORT: SUCCESS")

        return 0

    except Exception as exc:

        print("\n[ERROR]", exc)

        return 1


if __name__ == "__main__":
    sys.exit(main())
