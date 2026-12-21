
from pathlib import Path
import sys
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.paths import EXTRACT, CLEAN


# ---------------------------------------------------------
# SETTINGS
# ---------------------------------------------------------

CATEGORY = "CM_previous_month_stock"
EXPECTED_DATE = "2026-10-27"
EXPECTED_DATE_COMPACT = "20261027"

INPUT_FOLDER = EXTRACT / CATEGORY
OUTPUT_FOLDER = CLEAN / CATEGORY

OUTPUT_FILE = OUTPUT_FOLDER / (
    f"cm_equity_previous_{EXPECTED_DATE_COMPACT}.csv"
)

AUDIT_FILE = OUTPUT_FOLDER / (
    f"cm_equity_previous_{EXPECTED_DATE_COMPACT}_audit.txt"
)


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
# FIND SOURCE FILE
# ---------------------------------------------------------

def find_source_file():

    if not INPUT_FOLDER.exists():
        raise FileNotFoundError(INPUT_FOLDER)

    files = [
        p for p in INPUT_FOLDER.rglob("*.csv")
        if p.is_file()
        and EXPECTED_DATE_COMPACT in p.name
    ]

    if len(files) != 1:
        raise RuntimeError(
            f"Expected exactly one CSV for {EXPECTED_DATE_COMPACT}; "
            f"found {len(files)}:\n"
            + "\n".join(str(p) for p in files)
        )

    return files[0]


# ---------------------------------------------------------
# CLEAN DATA
# ---------------------------------------------------------

def clean_data(source_file):

    df = pd.read_csv(
        source_file,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
        encoding="utf-8-sig"
    )

    original_rows = len(df)
    original_columns = list(df.columns)

    required = [
        "TradDt",
        "TckrSymb",
        "SctySrs",
        "FinInstrmId",
    ]

    missing = [c for c in required if c not in df.columns]

    if missing:
        raise ValueError(f"Required columns missing: {missing}")

    # Trim text
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()

    df["SctySrs"] = df["SctySrs"].str.upper()

    # Validate trading date
    dates = set(df["TradDt"].unique())

    if dates != {EXPECTED_DATE}:
        raise ValueError(
            f"Unexpected trading dates: {dates}; "
            f"expected {EXPECTED_DATE}"
        )

    # Keep EQ series
    eq_df = df.loc[df["SctySrs"] == "EQ"].copy()

    if eq_df.empty:
        raise RuntimeError("No EQ records found.")

    # Convert dates
    for col in DATE_COLUMNS:
        if col in eq_df.columns:
            eq_df[col] = pd.to_datetime(
                eq_df[col].replace("", pd.NA),
                format="%Y-%m-%d",
                errors="coerce"
            )

    # Convert numeric fields
    for col in NUMERIC_COLUMNS:
        if col in eq_df.columns:
            eq_df[col] = pd.to_numeric(
                eq_df[col].replace("", pd.NA),
                errors="coerce"
            )

    # Detect duplicates; do not remove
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

    missing_report = (
        eq_df.isna().sum()
        .loc[lambda x: x > 0]
        .sort_values(ascending=False)
    )

    return (
        eq_df,
        original_rows,
        duplicate_count,
        missing_report,
        original_columns
    )


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

def main():

    print("=" * 65)
    print(" ROLLOVERFORGE | CM PREVIOUS MONTH CLEANER")
    print("=" * 65)

    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

    source_file = find_source_file()

    (
        clean_df,
        original_rows,
        duplicate_count,
        missing_report,
        original_columns
    ) = clean_data(source_file)

    if clean_df.columns.tolist() != original_columns:
        raise RuntimeError("Column schema changed unexpectedly.")

    # Save cleaned output
    clean_df.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
        date_format="%Y-%m-%d"
    )

    # Reopen and validate saved output
    saved_df = pd.read_csv(
        OUTPUT_FILE,
        low_memory=False
    )

    if len(saved_df) != len(clean_df):
        raise RuntimeError("Saved row count mismatch.")

    if saved_df.columns.tolist() != original_columns:
        raise RuntimeError("Saved schema mismatch.")

    audit = [
        "ROLLOVERFORGE - CM PREVIOUS MONTH CLEANING AUDIT",
        "=" * 60,
        f"Source file      : {source_file}",
        f"Expected date    : {EXPECTED_DATE}",
        f"Original rows    : {original_rows:,}",
        f"EQ output rows   : {len(clean_df):,}",
        f"Original columns : {len(original_columns)}",
        f"Output columns   : {len(clean_df.columns)}",
        f"Duplicate rows   : {duplicate_count:,}",
        "",
        "MISSING VALUES",
        "-" * 60,
    ]

    if missing_report.empty:
        audit.append("No missing values.")
    else:
        for col, count in missing_report.items():
            audit.append(f"{col}: {int(count):,}")

    audit.extend([
        "",
        "CLEANING RULES",
        "-" * 60,
        "1. EQ series retained.",
        "2. All original columns preserved.",
        "3. Text whitespace trimmed.",
        "4. Date columns converted.",
        "5. Numeric columns converted.",
        "6. Duplicate records detected, not removed.",
        "7. Missing values reported, not filled.",
        "8. Original source file not modified.",
        "",
        f"Clean output: {OUTPUT_FILE}",
    ])

    AUDIT_FILE.write_text(
        "\n".join(audit),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)
    print(" CLEANING COMPLETED")
    print("=" * 65)

    print(f"Original rows : {original_rows:,}")
    print(f"EQ rows       : {len(clean_df):,}")
    print(f"Columns       : {len(clean_df.columns)}")
    print(f"Duplicates    : {duplicate_count:,}")

    print("\nClean file:")
    print(OUTPUT_FILE)

    print("\nAudit file:")
    print(AUDIT_FILE)

    print("\nFirst 5 records:")
    print(clean_df.head().to_string(index=False))

    print("\nSUCCESS — CM previous month only.")


if __name__ == "__main__":
    main()
