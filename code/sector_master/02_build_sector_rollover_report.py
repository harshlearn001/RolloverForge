from pathlib import Path
import re
import sys

import pandas as pd
from decimal import Decimal, InvalidOperation, ROUND_DOWN

# ============================================================
# ROLLOVERFORGE
# 02 | BUILD SECTOR-WISE ROLLOVER REPORT
#
# Purpose:
#   1. Discover the latest dated final rollover report.
#   2. Read the validated Sector Master.
#   3. Match each stock using SYMBOL.
#   4. Add SECTOR, INDUSTRY and CLASSIFICATION_STATUS.
#   5. Arrange stocks sector-wise.
#
# No financial calculations are performed here.
# All existing financial values are preserved.
# Source files are read-only.
# Existing output is never overwritten.
# ============================================================


# ------------------------------------------------------------
# SECTION 1: PROJECT PATHS
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = PROJECT_ROOT / "data" / "November_sheet_data"
FEATURES_DIR = DATA_ROOT / "05_ROLLOVER_FEATURES"

REFERENCE_DIR = PROJECT_ROOT / "data" / "reference"
SECTOR_FILE = REFERENCE_DIR / "Sector_Master_corrected_v1.csv"


# ------------------------------------------------------------
# SECTION 2: DYNAMIC FINAL REPORT DISCOVERY
# ------------------------------------------------------------

def discover_latest_final_report() -> tuple[Path, pd.Timestamp, str]:

    if not FEATURES_DIR.is_dir():
        raise FileNotFoundError(
            f"Features directory not found: {FEATURES_DIR}"
        )

    patterns = [
        "01_final_rollover_report_*.csv",
        "final_rollover_report_*.csv",
    ]

    candidates = {}

    for pattern in patterns:
        for path in FEATURES_DIR.glob(pattern):

            match = re.search(r"(\d{8})", path.stem)
            if not match:
                continue

            try:
                report_date = pd.to_datetime(
                    match.group(1),
                    format="%Y%m%d",
                    errors="raise",
                )
            except ValueError:
                continue

            candidates[path.resolve()] = report_date

    if not candidates:
        raise FileNotFoundError(
            "No date-stamped final rollover report found."
        )

    latest_date = max(candidates.values())

    latest_candidates = [
        path
        for path, date_value in candidates.items()
        if date_value == latest_date
    ]

    if len(latest_candidates) != 1:
        raise RuntimeError(
            "Multiple final rollover reports found for the latest date "
            f"{latest_date:%Y-%m-%d}:\n"
            + "\n".join(str(path) for path in latest_candidates)
            + "\nResolve the ambiguity before running Step 02."
        )

    selected_file = latest_candidates[0]

    suffix_match = re.search(
        r"\d{8}(.*)$",
        selected_file.stem,
    )

    report_suffix = (
        suffix_match.group(1).strip("_")
        if suffix_match
        else ""
    )

    return selected_file, latest_date, report_suffix


# ------------------------------------------------------------
# SECTION 3: COMMON HELPERS
# ------------------------------------------------------------

def normalize_symbols(series: pd.Series) -> pd.Series:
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


def load_file(path: Path, required: set[str]) -> pd.DataFrame:

    if not path.is_file():
        raise FileNotFoundError(path)

    df = pd.read_csv(
        path,
        low_memory=False,
        dtype={"SYMBOL": "string"},
    )

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"{path.name}: missing columns {sorted(missing)}. "
            f"Available columns: {df.columns.tolist()}"
        )

    return df


def find_column(
    columns: set[str],
    pattern: str,
    description: str,
) -> str:

    matches = [
        column
        for column in columns
        if re.fullmatch(pattern, column, flags=re.IGNORECASE)
    ]

    if len(matches) != 1:
        raise ValueError(
            f"Could not uniquely identify {description}. "
            f"Matches: {matches}"
        )

    return matches[0]


def identify_financial_columns(
    df: pd.DataFrame,
    report_date: pd.Timestamp,
) -> dict[str, str]:
    """
    Identify current and historical month-labelled columns.

    The current column is selected using the discovered report date.
    The remaining month-labelled column is treated as historical.
    """

    columns = set(df.columns)
    expected_month = report_date.strftime("%b_%Y").upper()

    expected_rollover = f"ROLLOVER_{expected_month}"
    expected_cost = f"ROLLOVER_COST_{expected_month}"

    if expected_rollover not in columns:
        raise ValueError(
            f"Current rollover column not found: {expected_rollover}. "
            f"Available columns: {sorted(columns)}"
        )

    if expected_cost not in columns:
        raise ValueError(
            f"Current rollover-cost column not found: {expected_cost}. "
            f"Available columns: {sorted(columns)}"
        )

    rollover_candidates = {
        column
        for column in columns
        if re.fullmatch(
            r"ROLLOVER_[A-Z]{3}_20\d{2}",
            column,
            flags=re.IGNORECASE,
        )
    }

    cost_candidates = {
        column
        for column in columns
        if re.fullmatch(
            r"ROLLOVER_COST_[A-Z]{3}_20\d{2}",
            column,
            flags=re.IGNORECASE,
        )
    }

    historical_rollover_candidates = (
        rollover_candidates - {expected_rollover}
    )

    historical_cost_candidates = (
        cost_candidates - {expected_cost}
    )

    if len(historical_rollover_candidates) != 1:
        raise ValueError(
            "Expected exactly one historical rollover column after "
            f"identifying {expected_rollover}. "
            f"Found: {sorted(historical_rollover_candidates)}"
        )

    if len(historical_cost_candidates) != 1:
        raise ValueError(
            "Expected exactly one historical rollover-cost column after "
            f"identifying {expected_cost}. "
            f"Found: {sorted(historical_cost_candidates)}"
        )

    return {
        "current_rollover": expected_rollover,
        "current_cost": expected_cost,
        "historical_rollover": next(iter(historical_rollover_candidates)),
        "historical_cost": next(iter(historical_cost_candidates)),
    }
def truncate_to_two_decimals(value):
    """
    Truncate numeric values to exactly 2 decimal places.
    Does NOT round.
    """

    if pd.isna(value):
        return pd.NA

    try:
        number = Decimal(str(value))

        return format(
            number.quantize(
                Decimal("0.01"),
                rounding=ROUND_DOWN
            ),
            ".2f"
        )

    except (InvalidOperation, ValueError):
        raise ValueError(
            f"Invalid numeric value during decimal formatting: {value}"
        )


def format_financial_columns(
    df: pd.DataFrame,
    financial_columns: dict[str, str],
) -> pd.DataFrame:
    """
    Truncate financial display values to 2 decimal places.

    RANK remains an integer.
    No financial calculations are performed.
    """

    result = df.copy()

    decimal_columns = [
        "SPOT",
        "M_O_M",
        "FUTURE_PRICE",
        "BASIS",
        financial_columns["current_rollover"],
        "AVG_ROLL_6M",
        financial_columns["current_cost"],
        "AVG_COST_6M",
        "DIFF",
        financial_columns["historical_rollover"],
        financial_columns["historical_cost"],
    ]

    for column in decimal_columns:

        if column not in result.columns:
            raise ValueError(
                f"Financial formatting column missing: {column}"
            )

        result[column] = result[column].map(
            truncate_to_two_decimals
        )

    return result

# ------------------------------------------------------------
# SECTION 4: LOAD FINAL ROLLOVER REPORT
# ------------------------------------------------------------

def load_rollover_report(
    rollover_file: Path,
    report_date: pd.Timestamp,
) -> tuple[pd.DataFrame, dict[str, str]]:

    df = load_file(
        rollover_file,
        {
            "SYMBOL",
            "SPOT",
            "M_O_M",
            "FUTURE_PRICE",
            "BASIS",
            "AVG_ROLL_6M",
            "AVG_COST_6M",
            "RANK",
            "DIFF",
        },
    )

    df["SYMBOL"] = normalize_symbols(df["SYMBOL"])

    if df["SYMBOL"].isna().any():
        raise ValueError("Blank symbols in rollover report.")

    if df["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate symbols in rollover report.")

    financial_columns = identify_financial_columns(df, report_date)

    df = format_financial_columns(df, financial_columns)

    return df, financial_columns


# ------------------------------------------------------------
# SECTION 5: LOAD SECTOR MASTER
# ------------------------------------------------------------

def load_sector_master() -> pd.DataFrame:

    df = load_file(
        SECTOR_FILE,
        {
            "SYMBOL",
            "SECTOR",
            "INDUSTRY",
            "CLASSIFICATION_STATUS",
        },
    )

    df["SYMBOL"] = normalize_symbols(df["SYMBOL"])

    if df["SYMBOL"].isna().any():
        raise ValueError("Blank symbols in Sector Master.")

    if df["SYMBOL"].duplicated().any():
        duplicates = df.loc[
            df["SYMBOL"].duplicated(False),
            "SYMBOL",
        ].tolist()

        raise ValueError(
            f"Duplicate symbols in Sector Master: {duplicates}"
        )

    if df["SECTOR"].isna().any() or df["SECTOR"].str.strip().eq("").any():
        raise ValueError("Missing sector assignments found.")

    if df["INDUSTRY"].isna().any() or df["INDUSTRY"].str.strip().eq("").any():
        raise ValueError("Missing industry assignments found.")

    # REVIEW_NOTE is optional in the reference master.
    if "REVIEW_NOTE" not in df.columns:
        df["REVIEW_NOTE"] = pd.NA

    return df[
        [
            "SYMBOL",
            "SECTOR",
            "INDUSTRY",
            "CLASSIFICATION_STATUS",
            "REVIEW_NOTE",
        ]
    ]


# ------------------------------------------------------------
# SECTION 6: MATCH FINANCIAL DATA WITH SECTOR DATA
# ------------------------------------------------------------

def merge_sector_data(
    rollover: pd.DataFrame,
    sector: pd.DataFrame,
) -> pd.DataFrame:
    """
    Match the current rollover universe to the broader permanent Sector Master.

    Every current rollover stock must have a Sector Master entry.
    Extra Sector Master symbols are allowed and are not added to the report.
    """

    rollover_symbols = set(rollover["SYMBOL"])
    sector_symbols = set(sector["SYMBOL"])

    missing_sector = sorted(rollover_symbols - sector_symbols)
    extra_sector = sorted(sector_symbols - rollover_symbols)

    if missing_sector:
        raise ValueError(
            "Current rollover stocks are missing from the Sector Master: "
            + ", ".join(missing_sector)
        )

    result = rollover.merge(
        sector,
        on="SYMBOL",
        how="left",
        validate="one_to_one",
        indicator=True,
    )

    if not result["_merge"].eq("both").all():
        missing_after_merge = result.loc[
            ~result["_merge"].eq("both"),
            "SYMBOL",
        ].tolist()
        raise ValueError(
            "Some current stocks did not receive sector classification: "
            + ", ".join(missing_after_merge)
        )

    result = result.drop(columns="_merge")
    result.attrs["extra_sector_symbols"] = extra_sector
    return result


# ------------------------------------------------------------
# SECTION 7: VALIDATE FINANCIAL VALUES
# ------------------------------------------------------------

def validate_financial_values(
    original: pd.DataFrame,
    result: pd.DataFrame,
    financial_columns: dict[str, str],
) -> None:

    if len(original) != len(result):
        raise ValueError(
            "Stock count changed after sector merge."
        )

    if result["SYMBOL"].duplicated().any():
        raise ValueError(
            "Duplicate symbols after sector merge."
        )

    financial_fields = [
        "SPOT",
        "M_O_M",
        "FUTURE_PRICE",
        "BASIS",
        financial_columns["current_rollover"],
        "AVG_ROLL_6M",
        financial_columns["current_cost"],
        "AVG_COST_6M",
        "RANK",
        "DIFF",
        financial_columns["historical_rollover"],
        financial_columns["historical_cost"],
    ]

    before = (
        original.set_index("SYMBOL")
        .sort_index()
    )

    after = (
        result.set_index("SYMBOL")
        .sort_index()
    )

    for column in financial_fields:

        before_values = pd.to_numeric(
            before[column],
            errors="coerce",
        )

        after_values = pd.to_numeric(
            after[column],
            errors="coerce",
        )

        if not before_values.equals(after_values):
            raise ValueError(
                f"Financial values changed during merge: {column}"
            )


# ------------------------------------------------------------
# SECTION 8: ORGANIZE REPORT BY SECTOR
# ------------------------------------------------------------

def arrange_sector_report(df: pd.DataFrame) -> pd.DataFrame:

    df["RANK"] = pd.to_numeric(
        df["RANK"],
        errors="coerce",
    )

    return (
        df.sort_values(
            [
                "SECTOR",
                "INDUSTRY",
                "RANK",
                "SYMBOL",
            ],
            na_position="last",
        )
        .reset_index(drop=True)
    )


# ------------------------------------------------------------
# SECTION 9: MAIN PROGRAM
# ------------------------------------------------------------

def main() -> int:

    print("=" * 72)
    print("ROLLOVERFORGE | SECTOR-WISE ROLLOVER REPORT")
    print("=" * 72)

    try:

        # Discover the current final report.
        rollover_file, report_date, report_suffix = (
            discover_latest_final_report()
        )

        date_suffix = report_date.strftime("%Y%m%d")

        output_suffix = (
            f"_{report_suffix}"
            if report_suffix
            else ""
        )

        output_file = (
            FEATURES_DIR
            / (
                f"02_final_rollover_report_sectorwise_"
                f"{date_suffix}{output_suffix}.csv"
            )
        )

        print("\nSELECTED INPUT:")
        print("Rollover report:", rollover_file)
        print("Report date    :", report_date.date())

        # Protect existing output.
        if output_file.exists():
            raise FileExistsError(
                f"Output already exists: {output_file}"
            )

        # Step A: Load financial report.
        rollover, financial_columns = load_rollover_report(
            rollover_file,
            report_date,
        )

        # Step B: Load Sector Master.
        sector = load_sector_master()

        # Step C: Match by stock symbol.
        result = merge_sector_data(
            rollover,
            sector,
        )
        extra_sector_symbols = result.attrs.get(
            "extra_sector_symbols",
            [],
        )

        # Step D: Verify financial values remain unchanged.
        validate_financial_values(
            rollover,
            result,
            financial_columns,
        )

        # Step E: Format financial values to 2 decimal places.
        # Truncation only. No rounding. RANK remains unchanged.

        result = format_financial_columns(
            result,
            financial_columns,
        )

        # Step F: Arrange report sector-wise.
        # Step E: Format financial values to 2 decimal places.
        # Truncation only. No rounding.

        result = format_financial_columns(
            result,
            financial_columns,
        )

        # Step F: Arrange report sector-wise.
        result = arrange_sector_report(result)

        # Step G: Keep RANK as an integer.
        result["RANK"] = pd.to_numeric(
            result["RANK"],
            errors="raise",
        ).astype("Int64")

        # Step H: Save report.
        FEATURES_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        result.to_csv(
            output_file,
            index=False,
        )

        # ----------------------------------------------------
        # DISPLAY SUMMARY
        # ----------------------------------------------------

        print("\nTOTAL STOCKS:", len(result))
        print("TOTAL SECTORS:", result["SECTOR"].nunique())
        print("SECTOR MASTER RECORDS:", len(sector))
        print("EXTRA REFERENCE SYMBOLS ALLOWED:", len(extra_sector_symbols))
        if extra_sector_symbols:
            print(
                "EXTRA REFERENCE SYMBOLS (RETAINED IN MASTER):",
                ", ".join(extra_sector_symbols),
            )
        print(
            "UNIVERSE VALIDATION: CURRENT STOCKS MUST BE COVERED; "
            "EXTRA MASTER SYMBOLS ALLOWED"
        )

        print("\nFINANCIAL COLUMNS:")
        for name, column in financial_columns.items():
            print(f"{name}: {column}")

        print("\nCLASSIFICATION STATUS:")
        print(
            result["CLASSIFICATION_STATUS"]
            .value_counts(dropna=False)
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

        sample_columns = [
            "SECTOR",
            "INDUSTRY",
            "SYMBOL",
            financial_columns["current_rollover"],
            "AVG_ROLL_6M",
            financial_columns["current_cost"],
            "AVG_COST_6M",
            "DIFF",
            "RANK",
            "CLASSIFICATION_STATUS",
        ]

        print(
            result[sample_columns]
            .head(20)
            .to_string(index=False)
        )

        print("\nOUTPUT SAVED:", output_file)
        print("FINANCIAL VALUES: PRESERVED")
        print("SOURCE FILES: NOT MODIFIED")
        print("VALIDATION: PASSED")

        return 0

    except Exception as exc:

        print("\n[ERROR]", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
