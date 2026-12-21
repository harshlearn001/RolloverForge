
from pathlib import Path
import sys
import pandas as pd


# ---------------------------------------------------------
# PROJECT PATHS
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.paths import EXTRACT, CLEAN


# ---------------------------------------------------------
# SETTINGS — CM LATEST MONTH ONLY
# ---------------------------------------------------------

CATEGORY = "CM_latest_month_stock"
EXPECTED_DATE = "2026-11-23"
EXPECTED_DATE_COMPACT = "20261123"

INPUT_FOLDER = EXTRACT / CATEGORY
OUTPUT_FOLDER = CLEAN / CATEGORY

OUTPUT_FILE = OUTPUT_FOLDER / (
    f"cm_equity_latest_{EXPECTED_DATE_COMPACT}.csv"
)

AUDIT_FILE = OUTPUT_FOLDER / (
    f"cm_equity_latest_{EXPECTED_DATE_COMPACT}_audit.txt"
)


# ---------------------------------------------------------
# COLUMN DEFINITIONS
# ---------------------------------------------------------

DATE_COLUMNS = [
    "TradDt",
    "BizDt",
    "XpryDt",
    "FininstrmActlXpryDt",
]

NUMERIC_COLUMNS = [
    "StrkPric",
    "OpnPric",
    "HghPric",
    "LwPric",
    "ClsPric",
    "LastPric",
    "PrvsClsgPric",
    "UndrlygPric",
    "SttlmPric",
    "OpnIntrst",
    "ChngInOpnIntrst",
    "TtlTradgVol",
    "TtlTrfVal",
    "TtlNbOfTxsExctd",
    "NewBrdLotQty",
]


# ---------------------------------------------------------
# FIND SOURCE CSV
# ---------------------------------------------------------

def find_source_file():

    if not INPUT_FOLDER.exists():
        raise FileNotFoundError(
            f"Input folder not found: {INPUT_FOLDER}"
        )

    files = [
        path
        for path in INPUT_FOLDER.rglob("*.csv")
        if path.is_file()
        and EXPECTED_DATE_COMPACT in path.name
    ]

    if len(files) != 1:
        raise RuntimeError(
            f"Expected exactly one CM CSV for "
            f"{EXPECTED_DATE_COMPACT}, found {len(files)}:\n"
            + "\n".join(str(p) for p in files)
        )

    return files[0]


# ---------------------------------------------------------
# CLEAN CM DATA
# ---------------------------------------------------------

def clean_data(source_file):

    print("\nReading source CSV...")
    print(source_file)

    df = pd.read_csv(
        source_file,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
        encoding="utf-8-sig"
    )

    original_rows = len(df)
    original_columns = list(df.columns)

    print(f"Source rows: {original_rows:,}")
    print(f"Source columns: {len(original_columns)}")

    # Validate expected schema
    required_columns = [
        "TradDt",
        "TckrSymb",
        "SctySrs",
        "FinInstrmId",
    ]

    missing_columns = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Required columns missing: {missing_columns}"
        )

    # Remove surrounding whitespace from text fields
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()

    # Normalize security series
    df["SctySrs"] = df["SctySrs"].str.upper()

    # Check the source trading date before filtering
    source_dates = set(
        df["TradDt"].dropna().astype(str).str.strip().unique()
    )

    if source_dates != {EXPECTED_DATE}:
        raise ValueError(
            f"Unexpected trading date(s): {source_dates}. "
            f"Expected only {EXPECTED_DATE}."
        )

    # Keep EQ equity series only
    eq_df = df.loc[df["SctySrs"] == "EQ"].copy()

    if eq_df.empty:
        raise RuntimeError(
            "No EQ-series records found. Cleaning stopped."
        )

    # Convert date columns
    for col in DATE_COLUMNS:
        if col in eq_df.columns:
            eq_df[col] = pd.to_datetime(
                eq_df[col].replace("", pd.NA),
                errors="coerce"
            )

    # Convert numeric columns
    for col in NUMERIC_COLUMNS:
        if col in eq_df.columns:
            eq_df[col] = pd.to_numeric(
                eq_df[col].replace("", pd.NA),
                errors="coerce"
            )

    # Detect duplicates without deleting any records
    duplicate_key = [
        "TradDt",
        "FinInstrmId",
        "TckrSymb",
        "SctySrs",
    ]

    duplicate_count = int(
        eq_df.duplicated(
            subset=duplicate_key,
            keep=False
        ).sum()
    )

    # Missing-value report
    missing_report = (
        eq_df.isna().sum()
        .loc[lambda x: x > 0]
        .sort_values(ascending=False)
    )

    return (
        eq_df,
        original_rows,
        len(df),
        duplicate_count,
        missing_report,
        original_columns
    )


# ---------------------------------------------------------
# SAVE CLEAN DATA AND AUDIT
# ---------------------------------------------------------

def main():

    print("=" * 65)
    print(" ROLLOVERFORGE | CM LATEST MONTH CLEANER")
    print("=" * 65)

    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

    source_file = find_source_file()

    (
        clean_df,
        original_rows,
        loaded_rows,
        duplicate_count,
        missing_report,
        original_columns
    ) = clean_data(source_file)

    # Confirm original source schema is preserved
    if list(clean_df.columns) != original_columns:
        raise RuntimeError(
            "Column schema changed unexpectedly. Output not saved."
        )

    # Save cleaned dataset
    clean_df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
        date_format="%Y-%m-%d"
    )

    # Build audit report
    audit_lines = [
        "ROLLOVERFORGE - CM LATEST MONTH CLEANING AUDIT",
        "=" * 55,
        f"Source file       : {source_file}",
        f"Expected date     : {EXPECTED_DATE}",
        f"Original rows     : {original_rows:,}",
        f"Loaded rows       : {loaded_rows:,}",
        f"EQ output rows    : {len(clean_df):,}",
        f"Original columns  : {len(original_columns)}",
        f"Output columns    : {len(clean_df.columns)}",
        f"Duplicate rows    : {duplicate_count:,}",
        "",
        "MISSING VALUES BY COLUMN",
        "-" * 55,
    ]

    if missing_report.empty:
        audit_lines.append("No missing values.")
    else:
        for col, count in missing_report.items():
            audit_lines.append(
                f"{col}: {int(count):,}"
            )

    audit_lines.extend([
        "",
        "CLEANING RULES",
        "-" * 55,
        "1. EQ security series retained.",
        "2. All original columns preserved.",
        "3. Text whitespace trimmed.",
        "4. Date columns converted.",
        "5. Numeric columns converted.",
        "6. Duplicate records detected, not removed.",
        "7. Missing values reported, not dropped.",
        "8. Original extracted source was not modified.",
        "",
        f"Clean output: {OUTPUT_FILE}",
    ])

    AUDIT_FILE.write_text(
        "\n".join(audit_lines),
        encoding="utf-8"
    )

    # Final validation
    saved_df = pd.read_csv(
        OUTPUT_FILE,
        low_memory=False
    )

    if len(saved_df) != len(clean_df):
        raise RuntimeError(
            "Saved output row count does not match cleaned data."
        )

    print("\n" + "=" * 65)
    print(" CLEANING COMPLETED")
    print("=" * 65)

    print(f"Original rows : {original_rows:,}")
    print(f"EQ rows       : {len(clean_df):,}")
    print(f"Columns       : {len(clean_df.columns)}")
    print(f"Duplicates    : {duplicate_count:,}")

    print(f"\nClean file:")
    print(OUTPUT_FILE)

    print(f"\nAudit file:")
    print(AUDIT_FILE)

    print("\nFirst 5 cleaned records:")
    print(clean_df.head().to_string(index=False))

    print("\nSUCCESS — CM latest folder only.")


if __name__ == "__main__":
    main()
