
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

OUTPUT_FOLDER = CLEAN / "FO_last_six_month" / "FUTURES"
OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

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


def is_footnote(row):
    combined = " ".join(
        row.astype(str).str.strip().tolist()
    ).upper()

    return (
        combined.startswith("*")
        and "OPEN_INT" in combined
        and "TRADING SYSTEM" in combined
    )


# ============================================================
# CLEAN ONE FUTURES FILE
# ============================================================

def clean_one_file(source_path):

    print("\n" + "=" * 70)
    print(f"PROCESSING: {source_path.name}")
    print("=" * 70)

    df = pd.read_csv(
        source_path,
        dtype=str,
        keep_default_na=False
    )

    df = normalize_columns(df)

    if df.columns.tolist() != EXPECTED_COLUMNS:
        raise ValueError(
            f"Schema mismatch: {source_path.name}\n"
            f"Expected: {EXPECTED_COLUMNS}\n"
            f"Found: {df.columns.tolist()}"
        )

    source_rows = len(df)

    # Identify the explanatory footnote.
    footnote_mask = df.apply(is_footnote, axis=1)

    footnote_count = int(footnote_mask.sum())

    if footnote_count != 1:
        raise ValueError(
            f"Expected exactly one explanatory footnote in "
            f"{source_path.name}; found {footnote_count}"
        )

    data = df.loc[~footnote_mask].copy()

    # --------------------------------------------------------
    # TEXT NORMALIZATION
    # --------------------------------------------------------

    for col in ["INSTRUMENT", "SYMBOL"]:
        data[col] = (
            data[col]
            .astype("string")
            .str.strip()
            .str.upper()
        )

    allowed_instruments = {"FUTSTK", "FUTIDX"}

    invalid_instruments = ~data["INSTRUMENT"].isin(
        allowed_instruments
    )

    if invalid_instruments.any():
        raise ValueError(
            f"Invalid instrument values in {source_path.name}:\n"
            f"{data.loc[invalid_instruments, 'INSTRUMENT'].value_counts()}"
        )

    if data["SYMBOL"].isna().any() or data["SYMBOL"].eq("").any():
        raise ValueError(
            f"Blank symbols found in {source_path.name}"
        )

    # --------------------------------------------------------
    # EXPIRY DATE
    # --------------------------------------------------------

    data["EXP_DATE"] = pd.to_datetime(
        data["EXP_DATE"].astype("string").str.strip(),
        format="%d/%m/%Y",
        errors="coerce"
    )

    if data["EXP_DATE"].isna().any():
        raise ValueError(
            f"Invalid expiry dates in {source_path.name}"
        )

    # --------------------------------------------------------
    # NUMERIC CONVERSION
    # --------------------------------------------------------

    for col in PRICE_COLUMNS + INTEGER_COLUMNS:

        original = data[col].astype("string").str.strip()

        converted = pd.to_numeric(
            original,
            errors="coerce"
        )

        if converted.isna().any():
            raise ValueError(
                f"Invalid numeric values in {col} "
                f"({source_path.name}): "
                f"{int(converted.isna().sum())}"
            )

        data[col] = converted

    # --------------------------------------------------------
    # INTEGER VALIDATION
    # --------------------------------------------------------

    for col in INTEGER_COLUMNS:

        fractional = data[col] % 1 != 0

        if fractional.any():
            raise ValueError(
                f"Fractional values in {col}: {source_path.name}"
            )

        if (data[col] < 0).any():
            raise ValueError(
                f"Negative values in {col}: {source_path.name}"
            )

        data[col] = data[col].astype("Int64")

    # --------------------------------------------------------
    # PRICE VALIDATION
    # --------------------------------------------------------

    for col in PRICE_COLUMNS:

        data[col] = data[col].astype("float64")

        if (data[col] < 0).any():
            raise ValueError(
                f"Negative values in {col}: {source_path.name}"
            )


# --------------------------------------------------------
# OHLC CONSISTENCY - FLAG, DO NOT MODIFY SOURCE VALUES
# --------------------------------------------------------

    bad_high = (
        data["HI_PRICE"]
        < data[["OPEN_PRICE", "LO_PRICE", "CLOSE_PRICE"]].max(axis=1)
    )

    bad_low = (
        data["LO_PRICE"]
        > data[["OPEN_PRICE", "HI_PRICE", "CLOSE_PRICE"]].min(axis=1)
    )

    ohlc_issues = data.loc[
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

    print(f"OHLC anomalies found: {len(ohlc_issues)}")

    if not ohlc_issues.empty:
        print(ohlc_issues.to_string(index=False))

    # --------------------------------------------------------
    # DUPLICATE CONTRACT VALIDATION
    # --------------------------------------------------------

    duplicate_mask = data.duplicated(
        subset=["INSTRUMENT", "SYMBOL", "EXP_DATE"],
        keep=False
    )

    if duplicate_mask.any():
        raise ValueError(
            f"Duplicate futures contracts found in "
            f"{source_path.name}:\n"
            f"{data.loc[duplicate_mask, ['INSTRUMENT', 'SYMBOL', 'EXP_DATE']]}"
        )

    # --------------------------------------------------------
    # SORT
    # --------------------------------------------------------

    data = data.sort_values(
        ["INSTRUMENT", "SYMBOL", "EXP_DATE"]
    ).reset_index(drop=True)

    # --------------------------------------------------------
    # TRADE DATE FROM SOURCE FILENAME
    # --------------------------------------------------------

    match = FILE_PATTERN.fullmatch(source_path.name)

    if not match:
        raise ValueError(
            f"Unexpected filename: {source_path.name}"
        )

    trade_date = pd.to_datetime(
        match.group(1),
        format="%d%m%Y"
    )

    date_text = trade_date.strftime("%Y%m%d")

    # --------------------------------------------------------
    # SAVE CLEANED FILE
    # --------------------------------------------------------

    output_path = (
        OUTPUT_FOLDER /
        f"fo_futures_{date_text}.csv"
    )

    data.to_csv(
        output_path,
        index=False,
        date_format="%Y-%m-%d"
    )

    # --------------------------------------------------------
    # AUDIT REPORT
    # --------------------------------------------------------

    audit_path = (
        OUTPUT_FOLDER /
        f"fo_futures_{date_text}_audit.txt"
    )

    instrument_counts = data["INSTRUMENT"].value_counts()

    with audit_path.open("w", encoding="utf-8") as audit:

        audit.write(f"Source file: {source_path}\n")
        audit.write(f"Trade date: {trade_date:%Y-%m-%d}\n")
        audit.write(f"Source rows: {source_rows}\n")
        audit.write(f"Footnotes excluded: {footnote_count}\n")
        audit.write(f"Clean contracts: {len(data)}\n")
        audit.write("Duplicate contracts: 0\n\n")

        audit.write("Instrument counts:\n")


        for instrument, count in instrument_counts.items():
            audit.write(f"{instrument}: {count}\n")

        # --------------------------------------------------------
        # OHLC ANOMALY AUDIT
        # --------------------------------------------------------

        audit.write("\nOHLC anomaly count:\n")
        audit.write(f"{len(ohlc_issues)}\n")

        if not ohlc_issues.empty:
            audit.write("\nOHLC anomaly details:\n")
            audit.write(
                ohlc_issues.to_string(index=False)
            )
            audit.write("\n")
        else:
            audit.write("No OHLC anomalies found.\n")

        audit.write("\nColumn dtypes:\n")


        audit.write("\nColumn dtypes:\n")

        for col, dtype in data.dtypes.items():
            audit.write(f"{col}: {dtype}\n")

    print(f"Source rows        : {source_rows:,}")
    print(f"Footnotes excluded : {footnote_count}")
    print(f"Clean contracts    : {len(data):,}")
    print(f"FUTSTK             : {instrument_counts.get('FUTSTK', 0):,}")
    print(f"FUTIDX             : {instrument_counts.get('FUTIDX', 0):,}")
    print(f"Saved              : {output_path}")

    return len(data)


# ============================================================
# MAIN
# ============================================================

def main():

    print("\nFO LAST SIX MONTHS - FUTURES CLEANER")
    print("=" * 70)

    if not SOURCE_FOLDER.exists():
        raise FileNotFoundError(
            f"Source folder not found: {SOURCE_FOLDER}"
        )

    # IMPORTANT: Recursive search because files are in date folders.
    source_files = sorted(
        path
        for path in SOURCE_FOLDER.rglob("fo*.csv")
        if FILE_PATTERN.fullmatch(path.name)
    )

    print(f"Source folder: {SOURCE_FOLDER}")
    print(f"Futures files discovered: {len(source_files)}")

    for path in source_files:
        print(f"  - {path.relative_to(SOURCE_FOLDER)}")

    if len(source_files) != 6:
        raise ValueError(
            f"Expected exactly 6 futures files, "
            f"found {len(source_files)}"
        )

    total_contracts = 0

    for source_path in source_files:
        total_contracts += clean_one_file(source_path)

    print("\n" + "=" * 70)
    print("FUTURES CLEANING COMPLETED")
    print("=" * 70)
    print(f"Files processed : {len(source_files)}")
    print(f"Total contracts : {total_contracts:,}")
    print(f"Output folder   : {OUTPUT_FOLDER}")


if __name__ == "__main__":
    main()
