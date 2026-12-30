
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
# SETTINGS — CM LATEST TRADING DATE
# ---------------------------------------------------------

CATEGORY = "CM_latest_month_stock"

INPUT_FOLDER = EXTRACT / CATEGORY
OUTPUT_FOLDER = CLEAN / CATEGORY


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
# FIND LATEST CM SOURCE CSV
# ---------------------------------------------------------

def find_source_file():

    if not INPUT_FOLDER.exists():
        raise FileNotFoundError(
            f"Input folder not found: {INPUT_FOLDER}"
        )

    csv_files = sorted(
        path for path in INPUT_FOLDER.rglob("*")
        if path.is_file() and path.suffix.lower() == ".csv"
    )

    if not csv_files:
        raise FileNotFoundError(
            f"No CSV files found in: {INPUT_FOLDER}"
        )

    valid_files = []
    invalid_files = []

    print("\nScanning CM source files...")

    for path in csv_files:

        try:

            # Inspect schema
            header = pd.read_csv(
                path,
                nrows=0,
                encoding="utf-8-sig"
            )

            if "TradDt" not in header.columns:
                continue

            # Read only trading date column
            dates_df = pd.read_csv(
                path,
                usecols=["TradDt"],
                dtype=str,
                keep_default_na=False,
                low_memory=False,
                encoding="utf-8-sig"
            )

            raw_dates = dates_df["TradDt"].str.strip()

            if raw_dates.empty:
                invalid_files.append(
                    f"{path} — empty trading date column"
                )
                continue

            parsed_dates = pd.to_datetime(
                raw_dates,
                errors="coerce",
                format="mixed"
            )

            if parsed_dates.isna().any():
                invalid_files.append(
                    f"{path} — invalid trading date values"
                )
                continue

            unique_dates = (
                parsed_dates.dt.normalize().unique()
            )

            if len(unique_dates) != 1:
                invalid_files.append(
                    f"{path} — contains multiple trading dates"
                )
                continue

            trading_date = pd.Timestamp(unique_dates[0])

            valid_files.append({
                "path": path,
                "date": trading_date
            })

            print(
                f"VALID | {trading_date:%Y-%m-%d} | {path.name}"
            )

        except Exception as exc:

            invalid_files.append(
                f"{path} — {exc}"
            )

    # Fail closed if any date-bearing CM file is invalid
    if invalid_files:
        raise RuntimeError(
            "CM source validation failed. "
            "Resolve these files before processing:\n"
            + "\n".join(invalid_files)
        )

    if not valid_files:
        raise RuntimeError(
            "No valid CM CSV files containing TradDt found."
        )

    # Identify latest available trading date
    latest_date = max(
        item["date"] for item in valid_files
    )

    latest_files = [
        item for item in valid_files
        if item["date"] == latest_date
    ]

    # Never select arbitrarily
    if len(latest_files) != 1:
        raise RuntimeError(
            f"Multiple CM files found for latest date "
            f"{latest_date:%Y-%m-%d}:\n"
            + "\n".join(
                str(item["path"])
                for item in latest_files
            )
        )

    selected_file = latest_files[0]["path"]

    print("\nLATEST CM SOURCE DETECTED")
    print("-" * 65)
    print(f"Trading date : {latest_date:%Y-%m-%d}")
    print(f"Compact date : {latest_date:%Y%m%d}")
    print(f"Source file  : {selected_file}")

    return (
        selected_file,
        latest_date.strftime("%Y-%m-%d"),
        latest_date.strftime("%Y%m%d")
    )


# ---------------------------------------------------------
# CLEAN CM DATA
# ---------------------------------------------------------

def clean_data(source_file, expected_date):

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

    # Remove surrounding whitespace
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()

    # Normalize security series
    df["SctySrs"] = df["SctySrs"].str.upper()

    # Validate source trading date
    source_dates = set(
        df["TradDt"].dropna().astype(str).str.strip().unique()
    )

    if source_dates != {expected_date}:
        raise ValueError(
            f"Unexpected trading date(s): {source_dates}. "
            f"Expected only {expected_date}."
        )

    # Keep EQ equity series only
    eq_df = df.loc[
        df["SctySrs"] == "EQ"
    ].copy()

    if eq_df.empty:
        raise RuntimeError(
            "No EQ-series records found. Cleaning stopped."
        )

    # Convert date columns
    for col in DATE_COLUMNS:

        if col in eq_df.columns:

            eq_df[col] = pd.to_datetime(
                eq_df[col].replace("", pd.NA),
                errors="coerce",
                format="mixed"
            )

    # Convert numeric columns
    for col in NUMERIC_COLUMNS:

        if col in eq_df.columns:

            eq_df[col] = pd.to_numeric(
                eq_df[col].replace("", pd.NA),
                errors="coerce"
            )

    # Detect duplicates without deleting records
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

    OUTPUT_FOLDER.mkdir(
        parents=True,
        exist_ok=True
    )

    # Discover latest available CM trading date
    source_file, expected_date, date_compact = (
        find_source_file()
    )

    # Dynamic output filenames
    output_file = OUTPUT_FOLDER / (
        f"cm_equity_latest_{date_compact}.csv"
    )

    audit_file = OUTPUT_FOLDER / (
        f"cm_equity_latest_{date_compact}_audit.txt"
    )

    # Clean data
    (
        clean_df,
        original_rows,
        loaded_rows,
        duplicate_count,
        missing_report,
        original_columns
    ) = clean_data(
        source_file,
        expected_date
    )

    # Confirm original schema is preserved
    if list(clean_df.columns) != original_columns:
        raise RuntimeError(
            "Column schema changed unexpectedly. "
            "Output not saved."
        )

    # Save cleaned dataset
    clean_df.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig",
        date_format="%Y-%m-%d"
    )

    # Build audit report
    audit_lines = [
        "ROLLOVERFORGE - CM LATEST MONTH CLEANING AUDIT",
        "=" * 55,
        f"Source file       : {source_file}",
        f"Detected date     : {expected_date}",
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

        audit_lines.append(
            "No missing values."
        )

    else:

        for col, count in missing_report.items():

            audit_lines.append(
                f"{col}: {int(count):,}"
            )

    audit_lines.extend([
        "",
        "CLEANING RULES",
        "-" * 55,
        "1. Latest available CM trading date detected automatically.",
        "2. EQ security series retained.",
        "3. All original columns preserved.",
        "4. Text whitespace trimmed.",
        "5. Date columns converted.",
        "6. Numeric columns converted.",
        "7. Duplicate records detected, not removed.",
        "8. Missing values reported, not dropped.",
        "9. Original extracted source was not modified.",
        "",
        f"Clean output: {output_file}",
    ])

    audit_file.write_text(
        "\n".join(audit_lines),
        encoding="utf-8"
    )

    # Final validation
    saved_df = pd.read_csv(
        output_file,
        low_memory=False
    )

    if len(saved_df) != len(clean_df):
        raise RuntimeError(
            "Saved output row count does not match cleaned data."
        )

    print("\n" + "=" * 65)
    print(" CLEANING COMPLETED")
    print("=" * 65)

    print(f"Detected date : {expected_date}")
    print(f"Original rows : {original_rows:,}")
    print(f"EQ rows       : {len(clean_df):,}")
    print(f"Columns       : {len(clean_df.columns)}")
    print(f"Duplicates    : {duplicate_count:,}")

    print("\nClean file:")
    print(output_file)

    print("\nAudit file:")
    print(audit_file)

    print("\nFirst 5 cleaned records:")
    print(
        clean_df.head().to_string(index=False)
    )

    print(
        "\nSUCCESS — Latest CM trading date processed."
    )


if __name__ == "__main__":
    main()
