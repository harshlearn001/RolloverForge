
from pathlib import Path
import sys
import re
from datetime import datetime

import pandas as pd


# ============================================================
# PROJECT PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.paths import EXTRACT, CLEAN


# ============================================================
# SOURCE DISCOVERY
# ============================================================

SOURCE_FOLDER = EXTRACT / "FO_latest_month"

candidates = [
    p for p in SOURCE_FOLDER.rglob("fo*.csv")
    if p.is_file()
    and re.fullmatch(r"fo\d{8}\.csv", p.name, re.IGNORECASE)
]

if len(candidates) != 1:
    raise RuntimeError(
        f"Expected exactly one FO futures CSV in {SOURCE_FOLDER}; "
        f"found {len(candidates)}: {[p.name for p in candidates]}"
    )

SOURCE_FILE = candidates[0]

match = re.fullmatch(
    r"fo(\d{2})(\d{2})(\d{4})\.csv",
    SOURCE_FILE.name,
    re.IGNORECASE
)

if not match:
    raise ValueError(f"Cannot extract trade date from {SOURCE_FILE.name}")

trade_date = datetime.strptime(
    "".join(match.groups()), "%d%m%Y"
)

TRADE_DATE_TEXT = trade_date.strftime("%Y%m%d")


# ============================================================
# OUTPUT PATHS
# ============================================================

OUTPUT_FOLDER = CLEAN / "FO_latest_month"
OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = (
    OUTPUT_FOLDER /
    f"fo_futures_latest_{TRADE_DATE_TEXT}.csv"
)

AUDIT_FILE = (
    OUTPUT_FOLDER /
    f"fo_futures_latest_{TRADE_DATE_TEXT}_audit.txt"
)


# ============================================================
# SCHEMA
# ============================================================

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
]

NUMERIC_COLUMNS = [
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

INTEGER_COLUMNS = [
    "OPEN_INT*",
    "TRD_QTY",
    "NO_OF_CONT",
    "NO_OF_TRADE",
]


# ============================================================
# READ SOURCE
# ============================================================

print("=" * 70)
print("FO LATEST FUTURES CLEANER")
print("=" * 70)

print("\nSource:", SOURCE_FILE)

raw = pd.read_csv(
    SOURCE_FILE,
    dtype=str,
    keep_default_na=False,
    encoding="utf-8-sig",
)

source_rows = len(raw)

# Normalize header whitespace.
raw.columns = raw.columns.str.strip()

if list(raw.columns) != EXPECTED_COLUMNS:
    raise ValueError(
        "Unexpected FO futures schema.\n"
        f"Expected: {EXPECTED_COLUMNS}\n"
        f"Received: {list(raw.columns)}"
    )

# Normalize whitespace in string fields.
for col in raw.columns:
    raw[col] = raw[col].str.strip()


# ============================================================
# IDENTIFY ACTUAL CONTRACT ROWS
# ============================================================

instrument_valid = raw["INSTRUMENT"].isin(["FUTSTK", "FUTIDX"])
symbol_valid = raw["SYMBOL"].ne("")

contract_mask = instrument_valid & symbol_valid

contracts = raw.loc[contract_mask].copy()
non_contracts = raw.loc[~contract_mask].copy()

# Confirm that excluded rows are explanatory footnotes,
# not malformed contract records.
footnote_mask = non_contracts.apply(
    lambda row: row.astype(str).str.contains(
        r"OPEN_INT as available",
        case=False,
        regex=True
    ).any(),
    axis=1
)

if len(non_contracts) != int(footnote_mask.sum()):
    raise ValueError(
        "Unexpected non-contract rows found. "
        "Stopping without writing output."
    )

footnote_count = int(footnote_mask.sum())


# ============================================================
# VALIDATE AND CONVERT EXPIRY
# ============================================================

contracts["EXP_DATE"] = pd.to_datetime(
    contracts["EXP_DATE"],
    format="%d/%m/%Y",
    errors="coerce",
)

invalid_expiry = contracts["EXP_DATE"].isna()

if invalid_expiry.any():
    raise ValueError(
        "Invalid expiry records found:\n"
        + contracts.loc[invalid_expiry].to_string(index=False)
    )


# ============================================================
# NUMERIC CONVERSION
# ============================================================

for col in NUMERIC_COLUMNS:
    original = contracts[col].copy()

    contracts[col] = pd.to_numeric(
        original,
        errors="coerce"
    )

    invalid = contracts[col].isna()

    if invalid.any():
        raise ValueError(
            f"Invalid numeric values in {col}:\n"
            + contracts.loc[invalid, ["SYMBOL", col]].to_string(
                index=False
            )
        )

# Validate integer columns before conversion.
for col in INTEGER_COLUMNS:
    fractional = contracts[col] % 1 != 0

    if fractional.any():
        raise ValueError(
            f"Fractional values found in integer column {col}."
        )

    if (contracts[col] < 0).any():
        raise ValueError(
            f"Negative values found in integer column {col}."
        )

    # Nullable 64-bit integer avoids precision loss.
    contracts[col] = contracts[col].astype("Int64")


# ============================================================
# PRICE VALIDATION
# ============================================================

price_violations = (
    (contracts["OPEN_PRICE"] <= 0)
    | (contracts["HI_PRICE"] <= 0)
    | (contracts["LO_PRICE"] <= 0)
    | (contracts["CLOSE_PRICE"] <= 0)
    | (contracts["HI_PRICE"] < contracts["LO_PRICE"])
    | (contracts["HI_PRICE"] < contracts["OPEN_PRICE"])
    | (contracts["HI_PRICE"] < contracts["CLOSE_PRICE"])
    | (contracts["LO_PRICE"] > contracts["OPEN_PRICE"])
    | (contracts["LO_PRICE"] > contracts["CLOSE_PRICE"])
)

if price_violations.any():
    raise ValueError(
        "Price consistency violations found:\n"
        + contracts.loc[
            price_violations,
            ["SYMBOL", "EXP_DATE"] + PRICE_COLUMNS
        ].to_string(index=False)
    )


# ============================================================
# DUPLICATE CONTRACT VALIDATION
# ============================================================

duplicate_mask = contracts.duplicated(
    subset=["INSTRUMENT", "SYMBOL", "EXP_DATE"],
    keep=False,
)

if duplicate_mask.any():
    raise ValueError(
        "Duplicate contract keys found:\n"
        + contracts.loc[
            duplicate_mask,
            ["INSTRUMENT", "SYMBOL", "EXP_DATE"]
        ].to_string(index=False)
    )


# ============================================================
# FINAL FORMATTING
# ============================================================

contracts["EXP_DATE"] = contracts["EXP_DATE"].dt.strftime(
    "%Y-%m-%d"
)

contracts = contracts[EXPECTED_COLUMNS].copy()

# Stable ordering for reproducible output.
contracts = contracts.sort_values(
    ["INSTRUMENT", "SYMBOL", "EXP_DATE"]
).reset_index(drop=True)


# ============================================================
# AUDIT
# ============================================================

audit_lines = [
    "FO LATEST FUTURES CLEANING AUDIT",
    "=" * 60,
    f"Source file: {SOURCE_FILE}",
    f"Trade date from filename: {trade_date:%Y-%m-%d}",
    "",
    f"Source rows: {source_rows}",
    f"Actual futures contracts: {len(contracts)}",
    f"Footnote rows excluded: {footnote_count}",
    f"FUTSTK contracts: {(contracts['INSTRUMENT'] == 'FUTSTK').sum()}",
    f"FUTIDX contracts: {(contracts['INSTRUMENT'] == 'FUTIDX').sum()}",
    "",
    f"Invalid expiry records: {int(invalid_expiry.sum())}",
    f"Duplicate contract keys: {int(duplicate_mask.sum())}",
    f"Price violations: {int(price_violations.sum())}",
    "",
    "OPEN INTEREST VALIDATION",
    f"Minimum OI: {int(contracts['OPEN_INT*'].min())}",
    f"Maximum OI: {int(contracts['OPEN_INT*'].max())}",
    "OI type: pandas nullable Int64",
    "",
    "EXPIRY DISTRIBUTION",
    contracts["EXP_DATE"].value_counts().sort_index().to_string(),
    "",
    "OUTPUT",
    str(OUTPUT_FILE),
    "",
    "SOURCE STATUS: NOT MODIFIED",
    "CLEANING STATUS: SUCCESS",
]

AUDIT_FILE.write_text(
    "\n".join(audit_lines),
    encoding="utf-8"
)


# ============================================================
# SAVE CLEAN DATA
# ============================================================

contracts.to_csv(
    OUTPUT_FILE,
    index=False,
    encoding="utf-8-sig",
)


# ============================================================
# SUMMARY
# ============================================================

print("\nSource rows:", source_rows)
print("Actual futures contracts:", len(contracts))
print("Footnote rows excluded:", footnote_count)

print("\nInstrument counts:")
print(contracts["INSTRUMENT"].value_counts().to_string())

print("\nExpiry distribution:")
print(
    contracts["EXP_DATE"].value_counts()
    .sort_index()
    .to_string()
)

print("\nOPEN_INT* range:")
print("Minimum:", int(contracts["OPEN_INT*"].min()))
print("Maximum:", int(contracts["OPEN_INT*"].max()))

print("\nDuplicate contract keys:", int(duplicate_mask.sum()))
print("Price violations:", int(price_violations.sum()))

print("\nClean file:")
print(OUTPUT_FILE)

print("\nAudit:")
print(AUDIT_FILE)

print("\nFO FUTURES CLEANING COMPLETED SUCCESSFULLY")
