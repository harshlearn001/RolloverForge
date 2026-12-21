
from pathlib import Path
import sys

import pandas as pd


# ============================================================
# ROLLOVERFORGE
# 02 | BUILD SECTOR-WISE ROLLOVER REPORT
#
# Purpose:
#   1. Read the final 218-stock rollover report.
#   2. Read the validated Sector Master.
#   3. Match each stock using SYMBOL.
#   4. Add SECTOR, INDUSTRY and CLASSIFICATION_STATUS.
#   5. Arrange stocks sector-wise.
#
# No financial calculations are performed here.
# All existing values are preserved.
# ============================================================


# ------------------------------------------------------------
# SECTION 1: PROJECT PATHS
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = PROJECT_ROOT / "data" / "November_sheet_data"

REFERENCE_DIR = PROJECT_ROOT / "data" / "reference"

FEATURES_DIR = DATA_ROOT / "05_ROLLOVER_FEATURES"


# Input 1: Final financial report
ROLLOVER_FILE = (
    FEATURES_DIR / "01_final_rollover_report_20261123.csv"
)

# Input 2: Sector master
SECTOR_FILE = (
    REFERENCE_DIR / "sector_master.csv"
)

# Output
OUTPUT_FILE = (
    FEATURES_DIR / "02_final_rollover_report_sectorwise_20261123.csv"
)


# ------------------------------------------------------------
# SECTION 2: LOAD FINAL ROLLOVER REPORT
# ------------------------------------------------------------

def load_rollover_report():

    if not ROLLOVER_FILE.is_file():
        raise FileNotFoundError(ROLLOVER_FILE)

    df = pd.read_csv(
        ROLLOVER_FILE,
        low_memory=False,
        dtype={"SYMBOL": "string"},
    )

    required = {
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
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Rollover report missing columns: {sorted(missing)}"
        )

    df["SYMBOL"] = (
        df["SYMBOL"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    if df["SYMBOL"].isna().any():
        raise ValueError("Blank symbols in rollover report.")

    if df["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate symbols in rollover report.")

    return df


# ------------------------------------------------------------
# SECTION 3: LOAD SECTOR MASTER
# ------------------------------------------------------------

def load_sector_master():

    if not SECTOR_FILE.is_file():
        raise FileNotFoundError(SECTOR_FILE)

    df = pd.read_csv(
        SECTOR_FILE,
        dtype="string",
    )

    required = {
        "SYMBOL",
        "SECTOR",
        "INDUSTRY",
        "CLASSIFICATION_STATUS",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Sector master missing columns: {sorted(missing)}"
        )

    df["SYMBOL"] = (
        df["SYMBOL"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    if df["SYMBOL"].isna().any():
        raise ValueError("Blank symbols in Sector Master.")

    if df["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate symbols in Sector Master.")

    if df["SECTOR"].isna().any():
        raise ValueError("Missing sector assignments found.")

    if df["INDUSTRY"].isna().any():
        raise ValueError("Missing industry assignments found.")

    return df[
        [
            "SYMBOL",
            "SECTOR",
            "INDUSTRY",
            "CLASSIFICATION_STATUS",
        ]
    ]


# ------------------------------------------------------------
# SECTION 4: MATCH FINANCIAL DATA WITH SECTOR DATA
# ------------------------------------------------------------

def merge_sector_data(rollover, sector):

    # Compare the stock lists before merging.
    rollover_symbols = set(rollover["SYMBOL"])

    sector_symbols = set(sector["SYMBOL"])

    missing_sector = sorted(
        rollover_symbols - sector_symbols
    )

    extra_sector = sorted(
        sector_symbols - rollover_symbols
    )

    if missing_sector:
        raise ValueError(
            f"Unclassified rollover stocks: {missing_sector}"
        )

    if extra_sector:
        raise ValueError(
            f"Extra sector symbols: {extra_sector}"
        )

    # One stock must have exactly one sector record.
    result = rollover.merge(
        sector,
        on="SYMBOL",
        how="left",
        validate="one_to_one",
        indicator=True,
    )

    if not result["_merge"].eq("both").all():
        raise ValueError(
            "Some stocks did not receive sector classification."
        )

    result = result.drop(columns="_merge")

    return result


# ------------------------------------------------------------
# SECTION 5: VALIDATE FINANCIAL VALUES
# ------------------------------------------------------------

def validate_financial_values(original, result):

    if len(original) != len(result):
        raise ValueError("Stock count changed after sector merge.")

    if result["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate symbols after sector merge.")

    # Confirm that sector mapping did not alter financial fields.
    financial_columns = [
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
    ]

    before = original.set_index("SYMBOL").sort_index()

    after = result.set_index("SYMBOL").sort_index()

    for column in financial_columns:

        before_values = pd.to_numeric(
            before[column],
            errors="coerce",
        )

        after_values = pd.to_numeric(
            after[column],
            errors="coerce",
        )

        # Values and missing-value positions must be identical.
        if not before_values.equals(after_values):
            raise ValueError(
                f"Financial values changed during merge: {column}"
            )


# ------------------------------------------------------------
# SECTION 6: ORGANIZE REPORT BY SECTOR
# ------------------------------------------------------------

def arrange_sector_report(df):

    # Sort stocks by sector and industry.
    # Within each industry, ranked stocks appear first.
    df["RANK"] = pd.to_numeric(
        df["RANK"],
        errors="coerce",
    )

    df = df.sort_values(
        [
            "SECTOR",
            "INDUSTRY",
            "RANK",
            "SYMBOL",
        ],
        na_position="last",
    ).reset_index(drop=True)

    return df


# ------------------------------------------------------------
# SECTION 7: MAIN PROGRAM
# ------------------------------------------------------------

def main():

    print("=" * 72)
    print("ROLLOVERFORGE | SECTOR-WISE ROLLOVER REPORT")
    print("=" * 72)

    try:

        # Protect existing output.
        if OUTPUT_FILE.exists():
            raise FileExistsError(
                f"Output already exists: {OUTPUT_FILE}"
            )

        # Step A: Load financial report.
        rollover = load_rollover_report()

        # Step B: Load Sector Master.
        sector = load_sector_master()

        # Step C: Match by stock symbol.
        result = merge_sector_data(
            rollover,
            sector,
        )

        # Step D: Verify financial values remain unchanged.
        validate_financial_values(
            rollover,
            result,
        )

        # Step E: Arrange report sector-wise.
        result = arrange_sector_report(result)

        # Step F: Save report.
        FEATURES_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        result.to_csv(
            OUTPUT_FILE,
            index=False,
        )

        # ----------------------------------------------------
        # DISPLAY SUMMARY
        # ----------------------------------------------------

        print("\nTOTAL STOCKS:", len(result))

        print(
            "TOTAL SECTORS:",
            result["SECTOR"].nunique(),
        )

        print("\nCLASSIFICATION STATUS:")

        print(
            result["CLASSIFICATION_STATUS"]
            .value_counts()
            .to_string()
        )

        print("\nSECTOR DISTRIBUTION:")

        print(
            result.groupby("SECTOR")["SYMBOL"]
            .count()
            .sort_values(ascending=False)
            .to_string()
        )

        print("\nSAMPLE SECTOR-WISE STOCKS:")

        print(
            result[
                [
                    "SECTOR",
                    "INDUSTRY",
                    "SYMBOL",
                    "ROLLOVER_NOV_2026",
                    "AVG_ROLL_6M",
                    "ROLLOVER_COST_NOV_2026",
                    "DIFF",
                    "RANK",
                    "CLASSIFICATION_STATUS",
                ]
            ]
            .head(20)
            .to_string(index=False)
        )

        print("\nOUTPUT SAVED:", OUTPUT_FILE)

        print("FINANCIAL VALUES: PRESERVED")

        print("SOURCE FILES: NOT MODIFIED")

        print("VALIDATION: PASSED")

        return 0

    except Exception as exc:

        print("\n[ERROR]", exc)

        return 1


if __name__ == "__main__":
    sys.exit(main())
