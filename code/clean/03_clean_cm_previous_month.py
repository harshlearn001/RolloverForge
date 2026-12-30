
from pathlib import Path
import sys
import pandas as pd


# =========================================================
# PROJECT PATHS
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.paths import EXTRACT, CLEAN


# =========================================================
# SETTINGS — CM PREVIOUS MONTH
# =========================================================

CATEGORY = "CM_previous_month_stock"

INPUT_FOLDER = EXTRACT / CATEGORY
OUTPUT_FOLDER = CLEAN / CATEGORY

# Current/latest month reference folder
LATEST_MONTH_FOLDER = EXTRACT / "CM_latest_month_stock"

# Latest cleaned CM output from Step 01
LATEST_CLEAN_FOLDER = CLEAN / "CM_latest_month_stock"


# =========================================================
# COLUMN DEFINITIONS
# =========================================================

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


# =========================================================
# DISCOVER TRADING DATES FROM CM FILES
# =========================================================

def discover_cm_files(folder):

    if not folder.exists():
        raise FileNotFoundError(
            f"CM folder not found: {folder}"
        )

    csv_files = sorted(
        path
        for path in folder.rglob("*")
        if path.is_file()
        and path.suffix.lower() == ".csv"
    )

    if not csv_files:
        raise FileNotFoundError(
            f"No CSV files found in: {folder}"
        )

    valid_files = []
    invalid_files = []

    for path in csv_files:

        try:

            header = pd.read_csv(
                path,
                nrows=0,
                encoding="utf-8-sig"
            )

            if "TradDt" not in header.columns:
                continue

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
                    f"{path} — multiple trading dates"
                )
                continue

            trading_date = pd.Timestamp(
                unique_dates[0]
            )

            valid_files.append({
                "path": path,
                "date": trading_date
            })

        except Exception as exc:

            invalid_files.append(
                f"{path} — {exc}"
            )

    # Fail closed on invalid CM files
    if invalid_files:
        raise RuntimeError(
            "CM source validation failed:\n"
            + "\n".join(invalid_files)
        )

    if not valid_files:
        raise RuntimeError(
            f"No valid CM trading-date files found in: {folder}"
        )

    return valid_files


# =========================================================
# FIND LATEST AVAILABLE TRADING DATE IN CURRENT MONTH
# =========================================================

def find_current_latest_date():

    print("\nDiscovering current/latest CM trading date...")

    # Prefer the cleaned output produced by Step 01
    if LATEST_CLEAN_FOLDER.exists():

        cleaned_files = sorted(
            LATEST_CLEAN_FOLDER.glob(
                "cm_equity_latest_????????.csv"
            )
        )

        if cleaned_files:

            dates = []

            for path in cleaned_files:

                try:
                    date = pd.to_datetime(
                        path.stem.replace(
                            "cm_equity_latest_", ""
                        ),
                        format="%Y%m%d",
                        errors="raise"
                    )

                    dates.append((date, path))

                except ValueError:
                    continue

            if dates:

                latest_date = max(
                    item[0] for item in dates
                )

                latest_matches = [
                    item for item in dates
                    if item[0] == latest_date
                ]

                if len(latest_matches) != 1:
                    raise RuntimeError(
                        "Multiple latest cleaned CM files found."
                    )

                print(
                    f"Current latest trading date: "
                    f"{latest_date:%Y-%m-%d}"
                )

                return latest_date

    # Fallback: inspect current-month extracted CM files
    current_files = discover_cm_files(
        LATEST_MONTH_FOLDER
    )

    latest_date = max(
        item["date"] for item in current_files
    )

    print(
        f"Current latest trading date: "
        f"{latest_date:%Y-%m-%d}"
    )

    return latest_date


# =========================================================
# FIND PREVIOUS MONTH'S LATEST CM SOURCE
# =========================================================

def find_source_file():

    current_latest_date = find_current_latest_date()

    # Previous calendar month
    previous_month = (
        current_latest_date.to_period("M") - 1
    )

    print("\nPREVIOUS MONTH TARGET")
    print("-" * 65)
    print(f"Reference date : {current_latest_date:%Y-%m-%d}")
    print(f"Target month   : {previous_month}")

    # Discover all previous-month source files
    source_files = discover_cm_files(
        INPUT_FOLDER
    )

    # Keep only records belonging to previous calendar month
    previous_month_files = [
        item for item in source_files
        if item["date"].to_period("M") == previous_month
    ]

    if not previous_month_files:
        raise RuntimeError(
            f"No CM source files found for previous month "
            f"{previous_month} in {INPUT_FOLDER}"
        )

    # Latest available trading date in previous month
    previous_latest_date = max(
        item["date"] for item in previous_month_files
    )

    matching_files = [
        item for item in previous_month_files
        if item["date"] == previous_latest_date
    ]

    # Never select arbitrarily
    if len(matching_files) != 1:
        raise RuntimeError(
            f"Multiple CM files found for "
            f"{previous_latest_date:%Y-%m-%d}:\n"
            + "\n".join(
                str(item["path"])
                for item in matching_files
            )
        )

    source_file = matching_files[0]["path"]

    print("\nSELECTED PREVIOUS MONTH CM SOURCE")
    print("-" * 65)
    print(
        f"Trading date : "
        f"{previous_latest_date:%Y-%m-%d}"
    )
    print(f"Source file  : {source_file}")

    return (
        source_file,
        previous_latest_date.strftime("%Y-%m-%d"),
        previous_latest_date.strftime("%Y%m%d")
    )


# =========================================================
# CLEAN CM DATA
# =========================================================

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

    # Validate required schema
    required = [
        "TradDt",
        "TckrSymb",
        "SctySrs",
        "FinInstrmId",
    ]

    missing = [
        col for col in required
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"Required columns missing: {missing}"
        )

    # Trim text
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()

    # Normalize security series
    df["SctySrs"] = df["SctySrs"].str.upper()

    # Validate trading date
    parsed_dates = pd.to_datetime(
        df["TradDt"],
        errors="coerce",
        format="mixed"
    )

    expected_timestamp = pd.Timestamp(expected_date)

    if (
        parsed_dates.isna().any()
        or parsed_dates.dt.normalize().nunique() != 1
        or parsed_dates.dt.normalize().iloc[0] != expected_timestamp
    ):
        raise ValueError(
            f"Unexpected trading dates. "
            f"Expected only {expected_date}."
        )

    # Keep EQ series
    eq_df = df.loc[
        df["SctySrs"] == "EQ"
    ].copy()

    if eq_df.empty:
        raise RuntimeError(
            "No EQ records found."
        )

    # Convert dates
    for col in DATE_COLUMNS:

        if col in eq_df.columns:

            eq_df[col] = pd.to_datetime(
                eq_df[col].replace("", pd.NA),
                format="mixed",
                errors="coerce"
            )

    # Convert numeric fields
    for col in NUMERIC_COLUMNS:

        if col in eq_df.columns:

            eq_df[col] = pd.to_numeric(
                eq_df[col].replace("", pd.NA),
                errors="coerce"
            )

    # Detect duplicates without deleting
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
        duplicate_count,
        missing_report,
        original_columns
    )


# =========================================================
# MAIN
# =========================================================

def main():

    print("=" * 65)
    print(" ROLLOVERFORGE | CM PREVIOUS MONTH CLEANER")
    print("=" * 65)

    OUTPUT_FOLDER.mkdir(
        parents=True,
        exist_ok=True
    )

    # Discover previous month's latest trading date
    (
        source_file,
        expected_date,
        date_compact
    ) = find_source_file()

    # Dynamic output filenames
    output_file = OUTPUT_FOLDER / (
        f"cm_equity_previous_{date_compact}.csv"
    )

    audit_file = OUTPUT_FOLDER / (
        f"cm_equity_previous_{date_compact}_audit.txt"
    )

    # Clean data
    (
        clean_df,
        original_rows,
        duplicate_count,
        missing_report,
        original_columns
    ) = clean_data(
        source_file,
        expected_date
    )

    # Confirm original schema
    if clean_df.columns.tolist() != original_columns:
        raise RuntimeError(
            "Column schema changed unexpectedly."
        )

    # Save cleaned output
    clean_df.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig",
        date_format="%Y-%m-%d"
    )

    # Reopen and validate saved output
    saved_df = pd.read_csv(
        output_file,
        dtype=str,
        keep_default_na=False,
        low_memory=False,
        encoding="utf-8-sig"
    )

    if len(saved_df) != len(clean_df):
        raise RuntimeError(
            "Saved row count mismatch."
        )

    if saved_df.columns.tolist() != original_columns:
        raise RuntimeError(
            "Saved schema mismatch."
        )

    # Audit report
    audit = [
        "ROLLOVERFORGE - CM PREVIOUS MONTH CLEANING AUDIT",
        "=" * 60,
        f"Source file      : {source_file}",
        f"Detected date    : {expected_date}",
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

            audit.append(
                f"{col}: {int(count):,}"
            )

    audit.extend([
        "",
        "CLEANING RULES",
        "-" * 60,
        "1. Previous calendar month identified automatically.",
        "2. Latest available CM trading date selected.",
        "3. EQ series retained.",
        "4. All original columns preserved.",
        "5. Text whitespace trimmed.",
        "6. Date columns converted.",
        "7. Numeric columns converted.",
        "8. Duplicate records detected, not removed.",
        "9. Missing values reported, not filled.",
        "10. Original source file not modified.",
        "",
        f"Clean output: {output_file}",
    ])

    audit_file.write_text(
        "\n".join(audit),
        encoding="utf-8"
    )

    # Final results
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

    print("\nFirst 5 records:")
    print(
        clean_df.head().to_string(index=False)
    )

    print(
        "\nSUCCESS — Previous calendar month CM processed."
    )


# =========================================================
# EXECUTION
# =========================================================

if __name__ == "__main__":
    main()
