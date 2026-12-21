
from pathlib import Path
import sys
import re
import pandas as pd


# ============================================================
# PROJECT PATH
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.paths import EXTRACT, CLEAN


# ============================================================
# CONFIGURATION
# ============================================================

SOURCE_FOLDER = EXTRACT / "FO_last_six_month"

CLEAN_FOLDER = (
    CLEAN / "FO_last_six_month" / "FUTURES"
)

FILE_PATTERN = re.compile(
    r"fo(\d{8})\.csv",
    re.IGNORECASE
)

EXPECTED_COLUMNS = [
    "INSTRUMENT",
    "SYMBOL",
    "EXP_DATE",
    "OPEN_PRICE",
    "HI_PRICE",
    "LO_PRICE",
    "CLOSE_PRICE",
    "OPEN_INT*",
    "TRD_VAL",
    "TRD_QTY",
    "NO_OF_CONT",
    "NO_OF_TRADE",
]

PRICE_COLUMNS = [
    "OPEN_PRICE",
    "HI_PRICE",
    "LO_PRICE",
    "CLOSE_PRICE",
    "TRD_VAL",
]

INTEGER_COLUMNS = [
    "OPEN_INT*",
    "TRD_QTY",
    "NO_OF_CONT",
    "NO_OF_TRADE",
]

KEY_COLUMNS = [
    "INSTRUMENT",
    "SYMBOL",
    "EXP_DATE",
]


# ============================================================
# HELPERS
# ============================================================

def normalize_columns(df):

    df.columns = (
        df.columns.astype(str)
        .str.strip()
        .str.upper()
    )

    return df


def identify_footnote(df):

    mask = df.apply(
        lambda row: (
            " ".join(
                row.astype(str).str.strip().tolist()
            ).upper().startswith("*")
            and
            "OPEN_INT" in " ".join(
                row.astype(str).str.strip().tolist()
            ).upper()
            and
            "TRADING SYSTEM" in " ".join(
                row.astype(str).str.strip().tolist()
            ).upper()
        ),
        axis=1
    )

    return mask


def prepare_source(source_path):

    df = pd.read_csv(
        source_path,
        dtype=str,
        keep_default_na=False
    )

    df = normalize_columns(df)

    if df.columns.tolist() != EXPECTED_COLUMNS:
        raise ValueError(
            f"Source schema mismatch: {source_path.name}"
        )

    footnote_mask = identify_footnote(df)

    if int(footnote_mask.sum()) != 1:
        raise ValueError(
            f"Expected one footnote in {source_path.name}; "
            f"found {int(footnote_mask.sum())}"
        )

    data = df.loc[~footnote_mask].copy()

    for col in ["INSTRUMENT", "SYMBOL"]:
        data[col] = (
            data[col].astype("string").str.strip().str.upper()
        )

    data["EXP_DATE"] = pd.to_datetime(
        data["EXP_DATE"].astype("string").str.strip(),
        format="%d/%m/%Y",
        errors="coerce"
    )

    for col in PRICE_COLUMNS + INTEGER_COLUMNS:
        data[col] = pd.to_numeric(
            data[col].astype("string").str.strip(),
            errors="coerce"
        )

    return data.reset_index(drop=True)


def prepare_cleaned(clean_path):

    df = pd.read_csv(
        clean_path,
        dtype=str,
        keep_default_na=False
    )

    df = normalize_columns(df)

    if df.columns.tolist() != EXPECTED_COLUMNS:
        raise ValueError(
            f"Cleaned schema mismatch: {clean_path.name}"
        )

    for col in ["INSTRUMENT", "SYMBOL"]:
        df[col] = (
            df[col].astype("string").str.strip().str.upper()
        )

    df["EXP_DATE"] = pd.to_datetime(
        df["EXP_DATE"],
        format="%Y-%m-%d",
        errors="coerce"
    )

    for col in PRICE_COLUMNS + INTEGER_COLUMNS:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    return df.reset_index(drop=True)


def calculate_ohlc_anomalies(df):

    bad_high = (
        df["HI_PRICE"]
        < df[["OPEN_PRICE", "LO_PRICE", "CLOSE_PRICE"]].max(axis=1)
    )

    bad_low = (
        df["LO_PRICE"]
        > df[["OPEN_PRICE", "HI_PRICE", "CLOSE_PRICE"]].min(axis=1)
    )

    return df.loc[
        bad_high | bad_low,
        [
            "INSTRUMENT",
            "SYMBOL",
            "EXP_DATE",
            "OPEN_PRICE",
            "HI_PRICE",
            "LO_PRICE",
            "CLOSE_PRICE",
        ]
    ].copy()


# ============================================================
# VALIDATE ONE FILE
# ============================================================

def validate_one_file(source_path):

    match = FILE_PATTERN.fullmatch(source_path.name)

    trade_date = pd.to_datetime(
        match.group(1),
        format="%d%m%Y"
    )

    date_text = trade_date.strftime("%Y%m%d")

    clean_path = (
        CLEAN_FOLDER / f"fo_futures_{date_text}.csv"
    )

    audit_path = (
        CLEAN_FOLDER /
        f"fo_futures_{date_text}_audit.txt"
    )

    print("\n" + "=" * 70)
    print(f"VALIDATING: {source_path.name}")
    print("=" * 70)

    if not clean_path.exists():
        raise FileNotFoundError(
            f"Cleaned file missing: {clean_path}"
        )

    if not audit_path.exists():
        raise FileNotFoundError(
            f"Audit file missing: {audit_path}"
        )

    source = prepare_source(source_path)
    cleaned = prepare_cleaned(clean_path)

    # --------------------------------------------------------
    # ROW COUNTS
    # --------------------------------------------------------

    source_count = len(source)
    clean_count = len(cleaned)

    if source_count != clean_count:
        raise ValueError(
            f"Row count mismatch: source={source_count}, "
            f"cleaned={clean_count}"
        )

    # --------------------------------------------------------
    # BASIC DATA VALIDATION
    # --------------------------------------------------------

    if cleaned["SYMBOL"].isna().any():
        raise ValueError("Blank symbols found")

    if cleaned["SYMBOL"].eq("").any():
        raise ValueError("Empty symbols found")

    if cleaned["EXP_DATE"].isna().any():
        raise ValueError("Invalid expiry dates found")

    for col in PRICE_COLUMNS + INTEGER_COLUMNS:

        if cleaned[col].isna().any():
            raise ValueError(
                f"Missing or invalid numeric values: {col}"
            )

    for col in INTEGER_COLUMNS:

        if (cleaned[col] % 1 != 0).any():
            raise ValueError(
                f"Fractional integer values found: {col}"
            )

        if (cleaned[col] < 0).any():
            raise ValueError(
                f"Negative integer values found: {col}"
            )

    for col in PRICE_COLUMNS:

        if (cleaned[col] < 0).any():
            raise ValueError(
                f"Negative values found: {col}"
            )

    # --------------------------------------------------------
    # DUPLICATE VALIDATION
    # --------------------------------------------------------

    duplicates = cleaned.duplicated(
        subset=KEY_COLUMNS,
        keep=False
    )

    duplicate_count = int(duplicates.sum())

    if duplicate_count:
        raise ValueError(
            f"Duplicate contract keys found: {duplicate_count}"
        )

    # --------------------------------------------------------
    # SOURCE VS CLEANED VALUE COMPARISON
    # --------------------------------------------------------

    source_sorted = source.sort_values(
        KEY_COLUMNS
    ).reset_index(drop=True)

    clean_sorted = cleaned.sort_values(
        KEY_COLUMNS
    ).reset_index(drop=True)

    for col in EXPECTED_COLUMNS:

        if col in ["INSTRUMENT", "SYMBOL"]:
            left = source_sorted[col].astype(str)
            right = clean_sorted[col].astype(str)

        elif col == "EXP_DATE":
            left = source_sorted[col]
            right = clean_sorted[col]

        elif col in INTEGER_COLUMNS:
            left = source_sorted[col].astype("Int64")
            right = clean_sorted[col].astype("Int64")

        else:
            left = source_sorted[col].astype("float64")
            right = clean_sorted[col].astype("float64")

        if not left.equals(right):
            mismatch = left.ne(right)

            raise ValueError(
                f"Source/cleaned mismatch in {col}: "
                f"{int(mismatch.sum())} records"
            )

    # --------------------------------------------------------
    # OHLC ANOMALY VALIDATION
    # --------------------------------------------------------

    anomalies = calculate_ohlc_anomalies(cleaned)

    # --------------------------------------------------------
    # AUDIT REPORT VALIDATION
    # --------------------------------------------------------

    audit_text = audit_path.read_text(
        encoding="utf-8"
    )

    expected_audit_lines = [
        f"Source rows: {len(source) + 1}",
        "Footnotes excluded: 1",
        f"Clean contracts: {clean_count}",
        "Duplicate contracts: 0",
        f"{len(anomalies)}",
    ]

    for expected_line in expected_audit_lines:
        if expected_line not in audit_text:
            raise ValueError(
                f"Audit mismatch in {audit_path.name}: "
                f"{expected_line}"
            )

    if "OHLC anomaly count:" not in audit_text:
        raise ValueError(
            f"OHLC audit section missing: {audit_path.name}"
        )

    # --------------------------------------------------------
    # SUMMARY
    # --------------------------------------------------------

    instrument_counts = cleaned["INSTRUMENT"].value_counts()

    print(f"Source contracts       : {source_count:,}")
    print(f"Cleaned contracts      : {clean_count:,}")
    print(f"FUTSTK                 : {instrument_counts.get('FUTSTK', 0):,}")
    print(f"FUTIDX                 : {instrument_counts.get('FUTIDX', 0):,}")
    print(f"Duplicate contract keys: {duplicate_count}")
    print(f"OHLC anomalies         : {len(anomalies)}")
    print("Source values          : MATCH")
    print("Audit report           : MATCH")

    if not anomalies.empty:
        print("\nOHLC anomaly details:")
        print(anomalies.to_string(index=False))

    print("VALIDATION: PASSED")

    return {
        "date": trade_date.strftime("%Y-%m-%d"),
        "contracts": clean_count,
        "futstk": int(instrument_counts.get("FUTSTK", 0)),
        "futidx": int(instrument_counts.get("FUTIDX", 0)),
        "ohlc_anomalies": len(anomalies),
    }


# ============================================================
# MAIN
# ============================================================

def main():

    print("\nFO LAST SIX MONTHS - FUTURES VALIDATOR")
    print("=" * 70)

    if not SOURCE_FOLDER.exists():
        raise FileNotFoundError(SOURCE_FOLDER)

    if not CLEAN_FOLDER.exists():
        raise FileNotFoundError(CLEAN_FOLDER)

    source_files = sorted(
        path
        for path in SOURCE_FOLDER.rglob("fo*.csv")
        if FILE_PATTERN.fullmatch(path.name)
    )

    if len(source_files) != 6:
        raise ValueError(
            f"Expected 6 source files, found {len(source_files)}"
        )

    results = []

    for source_path in source_files:
        results.append(validate_one_file(source_path))

    summary = pd.DataFrame(results)

    print("\n" + "=" * 70)
    print("FINAL FUTURES VALIDATION SUMMARY")
    print("=" * 70)

    print(summary.to_string(index=False))

    print("\nTOTAL CONTRACTS:", f"{summary['contracts'].sum():,}")
    print("TOTAL FUTSTK:", f"{summary['futstk'].sum():,}")
    print("TOTAL FUTIDX:", f"{summary['futidx'].sum():,}")
    print(
        "TOTAL OHLC ANOMALIES:",
        f"{summary['ohlc_anomalies'].sum():,}"
    )

    print("\nALL SIX FILES VALIDATED SUCCESSFULLY")


if __name__ == "__main__":
    main()
