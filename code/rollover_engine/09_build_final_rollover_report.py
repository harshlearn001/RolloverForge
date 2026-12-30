from pathlib import Path
import sys
import pandas as pd


# ============================================================
# ROLLOVERFORGE
# 09 | BUILD FINAL ROLLOVER REPORT
#
# Purpose:
#   Combine previously validated calculations.
#   No new financial calculations are performed here.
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

# Corporate-action-adjusted TEST file.
# Do not treat this report as production until BOSCHLTD's
# corporate action has been independently verified.
SPOT_FILE = FEATURES_DIR / "spot_M_o_M_20261229_CA_TEST.csv"

# Step 03 file name still has the old suffix, but its contents
# were confirmed to contain TRADE_DATE = 2026-12-29.
BASIS_FILE = FEATURES_DIR / "future_price_basis_20261123_v2.csv"

ROLLOVER_FILE = FEATURES_DIR / "rollover_percentage_20261229.csv"
AVG_ROLLOVER_FILE = FEATURES_DIR / "average_rollover_20261229.csv"
COST_FILE = FEATURES_DIR / "rollover_cost_20261229.csv"
AVG_COST_FILE = FEATURES_DIR / "average_rollover_cost_20261229.csv"
DIFF_RANK_FILE = FEATURES_DIR / "rollover_diff_rank_20261229.csv"

# Keep the output explicitly labelled as a test report.
OUTPUT_FILE = FEATURES_DIR / "01_final_rollover_report_20261229_CA_TEST.csv"

EXPECTED_TRADE_DATE = pd.Timestamp("2026-12-29")
EXPECTED_STOCK_COUNT = 218
TOLERANCE = 0.000001


# ------------------------------------------------------------
# SECTION 3: COMMON FILE READER
# ------------------------------------------------------------

def read_source(path: Path, required_columns: list[str]) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")

    df = pd.read_csv(
        path,
        low_memory=False,
        dtype={"SYMBOL": "string"},
    )

    missing = set(required_columns) - set(df.columns)
    if missing:
        raise ValueError(
            f"{path.name}: missing columns {sorted(missing)}. "
            f"Available columns: {df.columns.tolist()}"
        )

    df["SYMBOL"] = df["SYMBOL"].str.strip().str.upper()

    if df["SYMBOL"].isna().any() or df["SYMBOL"].eq("").any():
        raise ValueError(f"{path.name}: blank stock symbols found.")

    if df["SYMBOL"].duplicated().any():
        duplicates = df.loc[df["SYMBOL"].duplicated(), "SYMBOL"].tolist()
        raise ValueError(
            f"{path.name}: duplicate stock symbols found: {duplicates[:10]}"
        )

    return df


def numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


# ------------------------------------------------------------
# SECTION 4: LOAD SPOT AND M_O_M
# ------------------------------------------------------------

def load_spot() -> pd.DataFrame:
    df = read_source(
        SPOT_FILE,
        [
            "TRADE_DATE", "SYMBOL", "SPOT",
            "M_O_M_PCT", "CALC_STATUS",
        ],
    )

    return df[
        ["TRADE_DATE", "SYMBOL", "SPOT", "M_O_M_PCT", "CALC_STATUS"]
    ].rename(
        columns={
            "M_O_M_PCT": "M_O_M",
            "CALC_STATUS": "MOM_STATUS",
        }
    )


# ------------------------------------------------------------
# SECTION 5: LOAD FUTURE PRICE AND BASIS
# ------------------------------------------------------------

def load_basis() -> pd.DataFrame:
    df = read_source(
        BASIS_FILE,
        [
            "TRADE_DATE", "SYMBOL", "SPOT",
            "FUTURE_PRICE", "BASIS", "BASIS_STATUS",
        ],
    )

    return df[
        [
            "TRADE_DATE", "SYMBOL", "SPOT",
            "FUTURE_PRICE", "BASIS", "BASIS_STATUS",
        ]
    ].rename(
        columns={
            "TRADE_DATE": "BASIS_TRADE_DATE",
            "SPOT": "BASIS_SPOT",
        }
    )


# ------------------------------------------------------------
# SECTION 6: LOAD CURRENT DECEMBER ROLLOVER
# ------------------------------------------------------------

def load_rollover() -> pd.DataFrame:
    df = read_source(
        ROLLOVER_FILE,
        [
            "TRADE_DATE", "SYMBOL",
            "ROLLOVER_PCT", "ROLLOVER_STATUS",
        ],
    )

    return df[
        ["TRADE_DATE", "SYMBOL", "ROLLOVER_PCT", "ROLLOVER_STATUS"]
    ].rename(
        columns={
            "TRADE_DATE": "ROLLOVER_TRADE_DATE",
            "ROLLOVER_PCT": "ROLLOVER_DEC_2026",
        }
    )


# ------------------------------------------------------------
# SECTION 7: LOAD SIX-MONTH AVERAGE ROLLOVER + NOVEMBER VALUE
# ------------------------------------------------------------

def load_average_rollover() -> pd.DataFrame:
    df = read_source(
        AVG_ROLLOVER_FILE,
        [
            "SYMBOL",
            "AVG_ROLL_6M",
            "AVG_ROLL_AVAILABLE",
            "VALID_MONTH_COUNT",
            "AVG_ROLL_STATUS",
            "ROLLOVER_NOV_2026",
            "STATUS_NOV_2026",
        ],
    )

    return df[
        [
            "SYMBOL",
            "AVG_ROLL_6M",
            "AVG_ROLL_AVAILABLE",
            "VALID_MONTH_COUNT",
            "AVG_ROLL_STATUS",
            "ROLLOVER_NOV_2026",
            "STATUS_NOV_2026",
        ]
    ].rename(
        columns={
            "VALID_MONTH_COUNT": "VALID_ROLL_MONTH_COUNT",
            "STATUS_NOV_2026": "ROLLOVER_NOV_STATUS",
        }
    )


# ------------------------------------------------------------
# SECTION 8: LOAD CURRENT DECEMBER ROLLOVER COST
# ------------------------------------------------------------

def load_current_cost() -> pd.DataFrame:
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

    return df[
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
            "ROLLOVER_COST_PCT": "ROLLOVER_COST_DEC_2026",
            "ROLLOVER_COST_STATUS": "ROLLOVER_COST_DEC_STATUS",
        }
    )


# ------------------------------------------------------------
# SECTION 9: LOAD SIX-MONTH AVERAGE COST + NOVEMBER VALUE
# ------------------------------------------------------------

def load_average_cost() -> pd.DataFrame:
    df = read_source(
        AVG_COST_FILE,
        [
            "SYMBOL",
            "AVG_COST_6M",
            "AVG_COST_AVAILABLE",
            "VALID_MONTH_COUNT",
            "AVG_COST_STATUS",
            "COST_NOV_2026",
            "STATUS_NOV_2026",
        ],
    )

    return df[
        [
            "SYMBOL",
            "AVG_COST_6M",
            "AVG_COST_AVAILABLE",
            "VALID_MONTH_COUNT",
            "AVG_COST_STATUS",
            "COST_NOV_2026",
            "STATUS_NOV_2026",
        ]
    ].rename(
        columns={
            "VALID_MONTH_COUNT": "VALID_COST_MONTH_COUNT",
            "COST_NOV_2026": "ROLLOVER_COST_NOV_2026",
            "STATUS_NOV_2026": "ROLLOVER_COST_NOV_STATUS",
        }
    )


# ------------------------------------------------------------
# SECTION 10: LOAD DIFF AND RANK
# ------------------------------------------------------------

def load_diff_rank() -> pd.DataFrame:
    df = read_source(
        DIFF_RANK_FILE,
        ["SYMBOL", "DIFF", "RANK"],
    )

    # Step 08 currently exports: SYMBOL, ROLLOVER, AVG. ROLL, RANK, DIFF.
    if {"ROLLOVER", "AVG. ROLL"}.issubset(df.columns):
        rollover_column = "ROLLOVER"
        average_column = "AVG. ROLL"
    elif {"ROLLOVER_PCT", "AVG_ROLL_6M"}.issubset(df.columns):
        rollover_column = "ROLLOVER_PCT"
        average_column = "AVG_ROLL_6M"
    else:
        raise ValueError(
            "DIFF/RANK file has unrecognized calculation columns. "
            f"Available columns: {df.columns.tolist()}"
        )

    return df[
        ["SYMBOL", rollover_column, average_column, "DIFF", "RANK"]
    ].rename(
        columns={
            rollover_column: "DIFF_ROLLOVER_CHECK",
            average_column: "DIFF_AVERAGE_CHECK",
        }
    )


# ------------------------------------------------------------
# SECTION 11: MATCH ALL FILES
# ------------------------------------------------------------

def merge_source(
    base: pd.DataFrame,
    addition: pd.DataFrame,
    source_name: str,
) -> pd.DataFrame:

    base_symbols = set(base["SYMBOL"])
    additional_symbols = set(addition["SYMBOL"])

    if base_symbols != additional_symbols:
        missing = sorted(base_symbols - additional_symbols)
        extra = sorted(additional_symbols - base_symbols)
        raise ValueError(
            f"{source_name}: stock universe mismatch.\n"
            f"Missing from source: {missing[:15]}\n"
            f"Extra in source: {extra[:15]}"
        )

    return base.merge(
        addition,
        on="SYMBOL",
        how="inner",
        validate="one_to_one",
    )


# ------------------------------------------------------------
# SECTION 12: VALIDATE INPUT CONSISTENCY
# ------------------------------------------------------------

def validate_consistency(df: pd.DataFrame) -> None:

    # All current-date datasets must agree.
    date_columns = [
        "TRADE_DATE",
        "BASIS_TRADE_DATE",
        "ROLLOVER_TRADE_DATE",
        "COST_TRADE_DATE",
    ]

    expected_dates = pd.to_datetime(
        df["TRADE_DATE"], errors="coerce"
    ).dt.normalize()

    if expected_dates.isna().any():
        raise ValueError("Spot input contains invalid TRADE_DATE values.")

    if not expected_dates.eq(EXPECTED_TRADE_DATE).all():
        raise ValueError(
            f"Expected trade date {EXPECTED_TRADE_DATE.date()} "
            "in spot input."
        )

    for column in date_columns[1:]:
        actual_dates = pd.to_datetime(
            df[column], errors="coerce"
        ).dt.normalize()

        if actual_dates.isna().any() or not expected_dates.equals(actual_dates):
            raise ValueError(f"Trading date mismatch in {column}.")

    # Spot price must match the Basis module.
    spot_difference = (
        numeric(df["SPOT"]) - numeric(df["BASIS_SPOT"])
    ).abs()

    if spot_difference.isna().any() or spot_difference.gt(0.01).any():
        raise ValueError("Spot price does not match Basis output.")

    # Future price must match current futures close used by cost module.
    future_difference = (
        numeric(df["FUTURE_PRICE"]) - numeric(df["CURRENT_CLOSE"])
    ).abs()

    if future_difference.isna().any() or future_difference.gt(0.01).any():
        raise ValueError(
            "Future Price does not match rollover cost input."
        )

    # Current December rollover must match Step 08's DIFF/RANK input.
    rollover_difference = (
        numeric(df["ROLLOVER_DEC_2026"])
        - numeric(df["DIFF_ROLLOVER_CHECK"])
    ).abs()

    comparable_roll = rollover_difference.notna()
    if comparable_roll.any() and not rollover_difference[comparable_roll].lt(TOLERANCE).all():
        raise ValueError(
            "Current rollover mismatch in DIFF/RANK input."
        )

    # Six-month average must match Step 08's DIFF/RANK input.
    average_difference = (
        numeric(df["AVG_ROLL_6M"])
        - numeric(df["DIFF_AVERAGE_CHECK"])
    ).abs()

    comparable_avg = average_difference.notna()
    if comparable_avg.any() and not average_difference[comparable_avg].lt(TOLERANCE).all():
        raise ValueError(
            "Average rollover mismatch in DIFF/RANK input."
        )

    # Independently verify Basis = Future Price - Spot.
    valid_basis = df["BASIS_STATUS"].eq("VALID")
    expected_basis = (
        numeric(df.loc[valid_basis, "FUTURE_PRICE"])
        - numeric(df.loc[valid_basis, "SPOT"])
    )
    actual_basis = numeric(df.loc[valid_basis, "BASIS"])

    if expected_basis.isna().any() or actual_basis.isna().any():
        raise ValueError("Valid Basis rows contain non-numeric values.")

    if not (expected_basis - actual_basis).abs().lt(TOLERANCE).all():
        raise ValueError("Final Basis consistency check failed.")

    # Independently verify rollover cost formula.
    valid_cost = df["ROLLOVER_COST_DEC_STATUS"].eq("VALID")

    current_close = numeric(df.loc[valid_cost, "CURRENT_CLOSE"])
    next_close = numeric(df.loc[valid_cost, "NEXT_CLOSE"])
    actual_cost = numeric(df.loc[valid_cost, "ROLLOVER_COST_DEC_2026"])

    if current_close.isna().any() or next_close.isna().any() or actual_cost.isna().any():
        raise ValueError("Valid rollover-cost rows contain non-numeric values.")

    if current_close.eq(0).any():
        raise ValueError("Current futures close is zero in a VALID cost row.")

    expected_cost = ((next_close - current_close) / current_close) * 100

    if not (expected_cost - actual_cost).abs().lt(TOLERANCE).all():
        raise ValueError("Final rollover cost consistency check failed.")


# ------------------------------------------------------------
# SECTION 13: BUILD FINAL REPORT
# ------------------------------------------------------------

def build_final_report() -> pd.DataFrame:
    print("\nLoading validated calculation files...")

    result = load_spot()
    original_count = len(result)

    result = merge_source(result, load_basis(), "Future Price and Basis")
    result = merge_source(result, load_rollover(), "Current December Rollover")
    result = merge_source(
        result, load_average_rollover(), "Average Rollover"
    )
    result = merge_source(
        result, load_current_cost(), "Current December Rollover Cost"
    )
    result = merge_source(
        result, load_average_cost(), "Average Rollover Cost"
    )
    result = merge_source(result, load_diff_rank(), "DIFF and RANK")

    if len(result) != original_count:
        raise ValueError(
            "Final report row count changed during merging."
        )

    validate_consistency(result)
    return result


# ------------------------------------------------------------
# SECTION 14: VALIDATE FINAL REPORT
# ------------------------------------------------------------

def validate_final_report(df: pd.DataFrame) -> None:

    if len(df) != EXPECTED_STOCK_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_STOCK_COUNT} stocks, found {len(df)}."
        )

    if df["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate stocks in final report.")

    # Valid DIFF rows must have ranks; unavailable DIFF rows must not.
    valid_diff = numeric(df["DIFF"]).notna()

    if df.loc[~valid_diff, "RANK"].notna().any():
        raise ValueError("Rows with unavailable DIFF contain ranks.")

    if df.loc[valid_diff, "RANK"].isna().any():
        raise ValueError("Rank missing for rows with valid DIFF.")

    # Current rollover percentage must be in the 0-100 range.
    valid_roll = df["ROLLOVER_STATUS"].eq("VALID")
    valid_roll_values = numeric(df.loc[valid_roll, "ROLLOVER_DEC_2026"])

    if valid_roll_values.isna().any() or not valid_roll_values.between(0, 100).all():
        raise ValueError("Current rollover percentage outside 0-100.")

    print("\nFINAL VALIDATION:")
    print("Total stocks:", len(df))
    print("Valid Spot/M_O_M:", df["MOM_STATUS"].eq("VALID").sum())
    print("Valid Basis:", df["BASIS_STATUS"].eq("VALID").sum())
    print("Valid Current Rollover:", valid_roll.sum())
    print(
        "Valid Current Rollover Cost:",
        df["ROLLOVER_COST_DEC_STATUS"].eq("VALID").sum(),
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

def main() -> int:
    print("=" * 72)
    print("ROLLOVERFORGE | FINAL MONTHLY ROLLOVER REPORT | CA TEST")
    print("=" * 72)
    print("Project root:", PROJECT_ROOT)
    print("Trade date:", EXPECTED_TRADE_DATE.date())
    print("Output:", OUTPUT_FILE)

    try:
        if OUTPUT_FILE.exists():
            raise FileExistsError(
                f"Output already exists; refusing to overwrite: {OUTPUT_FILE}"
            )

        # Confirm all expected source files before processing.
        input_files = [
            SPOT_FILE,
            BASIS_FILE,
            ROLLOVER_FILE,
            AVG_ROLLOVER_FILE,
            COST_FILE,
            AVG_COST_FILE,
            DIFF_RANK_FILE,
        ]

        missing_files = [str(path) for path in input_files if not path.is_file()]
        if missing_files:
            raise FileNotFoundError(
                "Missing input file(s):\n" + "\n".join(missing_files)
            )

        result = build_final_report()
        validate_final_report(result)

        # Remove only temporary cross-check columns.
        result = result.drop(
            columns=[
                "BASIS_TRADE_DATE",
                "BASIS_SPOT",
                "ROLLOVER_TRADE_DATE",
                "COST_TRADE_DATE",
                "CURRENT_CLOSE",
                "NEXT_CLOSE",
                "DIFF_ROLLOVER_CHECK",
                "DIFF_AVERAGE_CHECK",
                "AVG_ROLL_AVAILABLE",
                "VALID_ROLL_MONTH_COUNT",
                "AVG_ROLL_STATUS",
                "ROLLOVER_NOV_STATUS",
                "AVG_COST_AVAILABLE",
                "VALID_COST_MONTH_COUNT",
                "AVG_COST_STATUS",
                "ROLLOVER_COST_NOV_STATUS",
                "MOM_STATUS",
            ],
            errors="ignore",
        )

        report_columns = [
            "SYMBOL",
            "SPOT",
            "M_O_M",
            "FUTURE_PRICE",
            "BASIS",
            "ROLLOVER_DEC_2026",
            "AVG_ROLL_6M",
            "ROLLOVER_COST_DEC_2026",
            "AVG_COST_6M",
            "RANK",
            "DIFF",
            "ROLLOVER_NOV_2026",
            "ROLLOVER_COST_NOV_2026",
        ]

        missing_report_columns = set(report_columns) - set(result.columns)
        if missing_report_columns:
            raise ValueError(
                "Final report columns missing: "
                f"{sorted(missing_report_columns)}. "
                f"Available: {result.columns.tolist()}"
            )

        output = result[report_columns].copy()
        output = output.sort_values(
            ["RANK", "SYMBOL"],
            na_position="last",
        ).reset_index(drop=True)

        FEATURES_DIR.mkdir(parents=True, exist_ok=True)
        output.to_csv(OUTPUT_FILE, index=False)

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
                    "ROLLOVER_DEC_2026",
                    "AVG_ROLL_6M",
                    "ROLLOVER_COST_DEC_2026",
                    "AVG_COST_6M",
                    "DIFF",
                ],
            ].head(10).to_string(index=False)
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
                    "BOSCHLTD",
                ]
            )
        ]

        print(
            sample[
                [
                    "SYMBOL",
                    "ROLLOVER_DEC_2026",
                    "AVG_ROLL_6M",
                    "ROLLOVER_COST_DEC_2026",
                    "AVG_COST_6M",
                    "ROLLOVER_NOV_2026",
                    "ROLLOVER_COST_NOV_2026",
                    "RANK",
                    "DIFF",
                ]
            ].to_string(index=False)
        )

        print("\nFINAL REPORT SAVED:", OUTPUT_FILE)
        print("TOTAL ROWS:", len(output))
        print("SOURCE FILES: NOT MODIFIED")
        print("REPORT TYPE: CA TEST — NOT PRODUCTION")
        print("FINAL REPORT: SUCCESS")
        return 0

    except Exception as exc:
        print("\n[ERROR]", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
