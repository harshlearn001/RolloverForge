
from pathlib import Path
import sys
import math
import re
from datetime import datetime

import pandas as pd


# =========================================================
# PROJECT PATH
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.paths import CLEAN


# =========================================================
# SETTINGS — DYNAMIC LATEST CM FILE
# =========================================================

CATEGORY = "CM_latest_month_stock"

FOLDER = CLEAN / CATEGORY


# =========================================================
# AUTOMATIC LATEST CM FILE DISCOVERY
# =========================================================

def find_latest_clean_file():

    if not FOLDER.exists():
        raise FileNotFoundError(
            f"CM clean folder not found: {FOLDER}"
        )

    candidates = []

    for path in FOLDER.glob("cm_equity_latest_????????.csv"):

        if not path.is_file():
            continue

        match = re.search(
            r"_(\d{8})\.csv$",
            path.name,
            re.IGNORECASE
        )

        if not match:
            continue

        try:
            trade_date = datetime.strptime(
                match.group(1),
                "%Y%m%d"
            )

        except ValueError:
            continue

        candidates.append({
            "date": trade_date,
            "path": path
        })

    if not candidates:
        raise FileNotFoundError(
            f"No valid cleaned CM files found in: {FOLDER}"
        )

    # Identify latest available trading date
    latest_date = max(
        item["date"] for item in candidates
    )

    latest_files = [
        item for item in candidates
        if item["date"] == latest_date
    ]

    # Never select arbitrarily
    if len(latest_files) != 1:
        raise RuntimeError(
            f"Multiple cleaned CM files found for "
            f"{latest_date:%Y-%m-%d}:\n"
            + "\n".join(
                str(item["path"])
                for item in latest_files
            )
        )

    selected_file = latest_files[0]["path"]

    print("\nLATEST CLEANED CM FILE")
    print("-" * 65)
    print(f"Trading date : {latest_date:%Y-%m-%d}")
    print(f"Input file   : {selected_file}")

    return selected_file


# =========================================================
# AUTOMATIC TRADING DATE FROM FILENAME
# =========================================================

def get_trade_date(file_path):

    match = re.search(
        r"_(\d{8})\.csv$",
        file_path.name,
        re.IGNORECASE
    )

    if not match:
        raise ValueError(
            f"Cannot extract trading date from filename: "
            f"{file_path.name}"
        )

    try:
        return datetime.strptime(
            match.group(1),
            "%Y%m%d"
        ).strftime("%Y-%m-%d")

    except ValueError as exc:
        raise ValueError(
            f"Invalid date in filename: {file_path.name}"
        ) from exc


# =========================================================
# EXPECTED SCHEMA
# =========================================================

EXPECTED_COLUMNS = [
    "TradDt", "BizDt", "Sgmt", "Src", "FinInstrmTp",
    "FinInstrmId", "ISIN", "TckrSymb", "SctySrs",
    "XpryDt", "FininstrmActlXpryDt", "StrkPric",
    "OptnTp", "FinInstrmNm", "OpnPric", "HghPric",
    "LwPric", "ClsPric", "LastPric", "PrvsClsgPric",
    "UndrlygPric", "SttlmPric", "OpnIntrst",
    "ChngInOpnIntrst", "TtlTradgVol", "TtlTrfVal",
    "TtlNbOfTxsExctd", "SsnId", "NewBrdLotQty",
    "Rmks", "Rsvd1", "Rsvd2", "Rsvd3", "Rsvd4"
]


# =========================================================
# COLUMN DEFINITIONS
# =========================================================

DATE_COLUMNS = [
    "TradDt",
    "BizDt",
    "XpryDt",
    "FininstrmActlXpryDt",
]

PRICE_COLUMNS = [
    "StrkPric",
    "OpnPric",
    "HghPric",
    "LwPric",
    "ClsPric",
    "LastPric",
    "PrvsClsgPric",
    "UndrlygPric",
    "SttlmPric",
]

INTEGER_COLUMNS = [
    "FinInstrmId",
    "OpnIntrst",
    "ChngInOpnIntrst",
    "TtlTradgVol",
    "TtlNbOfTxsExctd",
    "NewBrdLotQty",
]

FLOAT_COLUMNS = [
    "TtlTrfVal"
]

IDENTIFIER_COLUMNS = [
    "FinInstrmId",
    "ISIN",
    "TckrSymb",
]


# =========================================================
# HELPERS
# =========================================================

def numeric_series(df, column):

    return pd.to_numeric(
        df[column].replace("", pd.NA),
        errors="coerce"
    )


# =========================================================
# MAIN VALIDATION
# =========================================================

def main():

    print("=" * 65)
    print(" ROLLOVERFORGE | CM LATEST DATA QUALITY AUDIT")
    print("=" * 65)

    # -----------------------------------------------------
    # 1. AUTOMATIC INPUT DISCOVERY
    # -----------------------------------------------------

    input_file = find_latest_clean_file()

    trade_date = get_trade_date(input_file)

    date_compact = trade_date.replace("-", "")

    # Dynamic report paths
    audit_file = (
        FOLDER /
        f"cm_equity_latest_{date_compact}_quality_audit.txt"
    )

    violation_file = (
        FOLDER /
        f"cm_equity_latest_{date_compact}_price_violations.csv"
    )

    if not input_file.is_file():
        raise FileNotFoundError(input_file)

    print(f"\nDetected trading date: {trade_date}")
    print(f"Input file: {input_file}")

    # -----------------------------------------------------
    # 2. READ CLEANED DATA
    # -----------------------------------------------------

    df = pd.read_csv(
        input_file,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
        low_memory=False
    )

    lines = [
        "ROLLOVERFORGE - CM LATEST DATA QUALITY AUDIT",
        "=" * 65,
        f"File: {input_file}",
        f"Automatically detected date: {trade_date}",
        f"Rows: {len(df):,}",
        f"Columns: {len(df.columns)}",
        ""
    ]

    failures = 0

    def check(name, passed, detail=""):

        nonlocal failures

        status = "PASS" if passed else "FAIL"

        lines.append(
            f"[{status}] {name}"
            + (f" | {detail}" if detail else "")
        )

        if not passed:
            failures += 1

    # -----------------------------------------------------
    # 3. SCHEMA VALIDATION
    # -----------------------------------------------------

    schema_ok = df.columns.tolist() == EXPECTED_COLUMNS

    check(
        "34-column schema and column order",
        schema_ok,
        f"Found {len(df.columns)} columns"
    )

    if not schema_ok:

        lines.append("\nActual columns:")
        lines.extend(df.columns.tolist())

        audit_file.write_text(
            "\n".join(lines),
            encoding="utf-8"
        )

        raise RuntimeError(
            f"Schema mismatch. See {audit_file}"
        )

    # -----------------------------------------------------
    # 4. EMPTY ROWS AND WHITESPACE
    # -----------------------------------------------------

    empty_rows = int(
        df.replace("", pd.NA).isna().all(axis=1).sum()
    )

    whitespace_issues = sum(
        int(df[col].ne(df[col].str.strip()).sum())
        for col in df.columns
    )

    check(
        "No completely empty rows",
        empty_rows == 0,
        f"Empty rows: {empty_rows}"
    )

    check(
        "No leading/trailing whitespace",
        whitespace_issues == 0,
        f"Whitespace issues: {whitespace_issues}"
    )

    # -----------------------------------------------------
    # 5. DATE VALIDATION
    # -----------------------------------------------------

    trade_dates = pd.to_datetime(
        df["TradDt"],
        format="%Y-%m-%d",
        errors="coerce"
    )

    invalid_trade_dates = int(
        trade_dates.isna().sum()
    )

    unique_trade_dates = sorted(
        trade_dates.dropna()
        .dt.strftime("%Y-%m-%d")
        .unique()
    )

    check(
        "Trading date format and value",
        invalid_trade_dates == 0
        and unique_trade_dates == [trade_date],
        f"Dates: {unique_trade_dates}; "
        f"invalid: {invalid_trade_dates}"
    )

    for col in DATE_COLUMNS:

        parsed = pd.to_datetime(
            df[col].replace("", pd.NA),
            format="%Y-%m-%d",
            errors="coerce"
        )

        invalid = int(
            (df[col].ne("") & parsed.isna()).sum()
        )

        check(
            f"{col} date format",
            invalid == 0,
            f"Invalid nonblank dates: {invalid}"
        )

    # -----------------------------------------------------
    # 6. IDENTIFIER VALIDATION
    # -----------------------------------------------------

    for col in IDENTIFIER_COLUMNS:

        values = df[col].astype(str)

        check(
            f"{col} preserved as text",
            values.map(
                lambda x: isinstance(x, str)
            ).all(),
            f"Nonblank values: {int(values.ne('').sum()):,}"
        )

    # -----------------------------------------------------
    # 7. NUMERIC VALIDATION
    # -----------------------------------------------------

    numeric_results = {}

    all_numeric_columns = (
        PRICE_COLUMNS
        + INTEGER_COLUMNS[1:]
        + FLOAT_COLUMNS
    )

    for col in all_numeric_columns:

        converted = numeric_series(df, col)

        invalid = int(
            (df[col].ne("") & converted.isna()).sum()
        )

        infinite = int(
            converted.map(
                lambda x: (
                    pd.notna(x)
                    and not math.isfinite(float(x))
                )
            ).sum()
        )

        numeric_results[col] = converted

        check(
            f"{col} numeric validity",
            invalid == 0 and infinite == 0,
            f"Invalid: {invalid}; infinite: {infinite}"
        )

    # -----------------------------------------------------
    # 8. INTEGER COMPATIBILITY
    # -----------------------------------------------------

    for col in INTEGER_COLUMNS[1:]:

        values = numeric_results[col].dropna()

        fractional = int(
            ((values % 1) != 0).sum()
        )

        check(
            f"{col} integer compatibility",
            fractional == 0,
            f"Fractional values: {fractional}"
        )

    fin_id = pd.to_numeric(
        df["FinInstrmId"],
        errors="coerce"
    )

    fin_id_invalid = int(
        fin_id.isna().sum()
    )

    fin_id_fractional = int(
        ((fin_id.dropna() % 1) != 0).sum()
    )

    check(
        "FinInstrmId numeric identifier validity",
        fin_id_invalid == 0 and fin_id_fractional == 0,
        f"Invalid: {fin_id_invalid}; "
        f"fractional: {fin_id_fractional}"
    )

    # -----------------------------------------------------
    # 9. OHLC PRICE CONSISTENCY
    # -----------------------------------------------------

    open_price = numeric_results["OpnPric"]
    high_price = numeric_results["HghPric"]
    low_price = numeric_results["LwPric"]
    close_price = numeric_results["ClsPric"]

    complete_prices = (
        open_price.notna()
        & high_price.notna()
        & low_price.notna()
        & close_price.notna()
    )

    tolerance = 0.000001

    high_invalid = (
        complete_prices
        & (
            (high_price + tolerance < open_price)
            | (high_price + tolerance < low_price)
            | (high_price + tolerance < close_price)
        )
    )

    low_invalid = (
        complete_prices
        & (
            (low_price - tolerance > open_price)
            | (low_price - tolerance > high_price)
            | (low_price - tolerance > close_price)
        )
    )

    price_violations = high_invalid | low_invalid

    violation_df = df.loc[price_violations].copy()

    check(
        "OHLC price consistency",
        int(price_violations.sum()) == 0,
        f"Violating rows: {int(price_violations.sum())}"
    )

    if not violation_df.empty:

        violation_df.to_csv(
            violation_file,
            index=False,
            encoding="utf-8-sig"
        )

    # -----------------------------------------------------
    # 10. NEGATIVE / ZERO PRICE CHECK
    # -----------------------------------------------------

    for col in [
        "OpnPric",
        "HghPric",
        "LwPric",
        "ClsPric"
    ]:

        values = numeric_results[col].dropna()

        negative = int((values < 0).sum())
        zero = int((values == 0).sum())

        check(
            f"{col} nonnegative",
            negative == 0,
            f"Negative: {negative}; zero: {zero}"
        )

    # -----------------------------------------------------
    # 11. DUPLICATE CHECK
    # -----------------------------------------------------

    duplicate_key = [
        "TradDt",
        "FinInstrmId",
        "TckrSymb",
        "SctySrs",
    ]

    duplicates = int(
        df.duplicated(
            subset=duplicate_key,
            keep=False
        ).sum()
    )

    check(
        "Duplicate business keys",
        duplicates == 0,
        f"Duplicate rows: {duplicates}"
    )

    # -----------------------------------------------------
    # 12. SUMMARY
    # -----------------------------------------------------

    lines.extend([
        "",
        "=" * 65,
        "SUMMARY",
        "=" * 65,
        f"Trading date: {trade_date}",
        f"Input file: {input_file}",
        f"Total checks failed: {failures}",
        f"Rows audited: {len(df):,}",
        f"Columns audited: {len(df.columns)}",
        f"Price rows checked: {int(complete_prices.sum()):,}",
        f"Price violations: {int(price_violations.sum()):,}",
        f"Duplicate rows: {duplicates:,}",
        "",
        "IMPORTANT:",
        "This audit does not modify the cleaned CSV.",
        "No missing values were filled.",
        "No records were deleted.",
        "No numeric precision was rounded.",
        "",
        f"Audit report: {audit_file}",
    ])

    if not violation_df.empty:
        lines.append(
            f"Price violation file: {violation_file}"
        )

    # -----------------------------------------------------
    # 13. SAVE AUDIT REPORT
    # -----------------------------------------------------

    audit_file.write_text(
        "\n".join(lines),
        encoding="utf-8"
    )

    print("\n".join(lines))

    print("\nAudit report:")
    print(audit_file)

    if not violation_df.empty:
        print("\nPrice violation file:")
        print(violation_file)

    # -----------------------------------------------------
    # 14. FINAL RESULT
    # -----------------------------------------------------

    if failures:

        raise RuntimeError(
            f"Quality audit found {failures} failed checks. "
            "Do not proceed to the next folder yet."
        )

    print("\n" + "=" * 65)
    print(" QUALITY AUDIT PASSED")
    print("=" * 65)


# =========================================================
# EXECUTION
# =========================================================

if __name__ == "__main__":
    main()
