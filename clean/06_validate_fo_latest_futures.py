
from pathlib import Path
import sys
import re
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.paths import EXTRACT, CLEAN

SOURCE_FOLDER = EXTRACT / "FO_latest_month"
OUTPUT_FOLDER = CLEAN / "FO_latest_month"

# Discover the source and output without hardcoding a trade date.
sources = [
    p for p in SOURCE_FOLDER.rglob("fo*.csv")
    if p.is_file()
    and re.fullmatch(r"fo\d{8}\.csv", p.name, re.IGNORECASE)
]

outputs = [
    p for p in OUTPUT_FOLDER.glob("fo_futures_latest_*.csv")
    if p.is_file()
]

if len(sources) != 1:
    raise RuntimeError(f"Expected 1 source file; found {len(sources)}")

if len(outputs) != 1:
    raise RuntimeError(f"Expected 1 clean output; found {len(outputs)}")

source_file = sources[0]
output_file = outputs[0]
audit_file = output_file.with_name(
    output_file.stem + "_audit.txt"
)

print("=" * 70)
print("FO LATEST FUTURES | INDEPENDENT OUTPUT VALIDATION")
print("=" * 70)

if not audit_file.exists():
    raise FileNotFoundError(audit_file)

raw = pd.read_csv(
    source_file,
    dtype=str,
    keep_default_na=False,
    encoding="utf-8-sig"
)
raw.columns = raw.columns.str.strip()

for col in raw.columns:
    raw[col] = raw[col].str.strip()

clean = pd.read_csv(
    output_file,
    encoding="utf-8-sig"
)

expected_columns = [
    "INSTRUMENT", "SYMBOL", "EXP_DATE",
    "OPEN_PRICE", "HI_PRICE", "LO_PRICE", "CLOSE_PRICE",
    "OPEN_INT*", "TRD_VAL", "TRD_QTY",
    "NO_OF_CONT", "NO_OF_TRADE"
]

print("\n1. FILES")
print("Source:", source_file)
print("Clean:", output_file)
print("Audit:", audit_file)

print("\n2. ROW AND COLUMN CHECKS")
print("Raw source rows:", len(raw))
print("Clean rows:", len(clean))
print("Clean columns:", len(clean.columns))
print("Expected columns:", len(expected_columns))
print("Column order correct:", list(clean.columns) == expected_columns)

# Identify genuine source contracts independently.
mask = (
    raw["INSTRUMENT"].isin(["FUTSTK", "FUTIDX"])
    & raw["SYMBOL"].ne("")
)

source_contracts = raw.loc[mask].copy()

print("\n3. SOURCE RECONCILIATION")
print("Source contract rows:", len(source_contracts))
print("Clean contract rows:", len(clean))
print("Row counts match:", len(source_contracts) == len(clean))

print("\n4. DATA QUALITY")
print("Blank symbols:", clean["SYMBOL"].isna().sum())
print("Blank instruments:", clean["INSTRUMENT"].isna().sum())
print("Duplicate contract keys:", clean.duplicated(
    ["INSTRUMENT", "SYMBOL", "EXP_DATE"]
).sum())

expiry = pd.to_datetime(clean["EXP_DATE"], errors="coerce")
print("Invalid expiry dates:", expiry.isna().sum())

numeric_columns = [
    "OPEN_PRICE", "HI_PRICE", "LO_PRICE", "CLOSE_PRICE",
    "OPEN_INT*", "TRD_VAL", "TRD_QTY",
    "NO_OF_CONT", "NO_OF_TRADE"
]

for col in numeric_columns:
    clean[col] = pd.to_numeric(clean[col], errors="coerce")

print("Numeric conversion failures:",
      int(clean[numeric_columns].isna().sum().sum()))

price_bad = (
    (clean["OPEN_PRICE"] <= 0)
    | (clean["HI_PRICE"] <= 0)
    | (clean["LO_PRICE"] <= 0)
    | (clean["CLOSE_PRICE"] <= 0)
    | (clean["HI_PRICE"] < clean["LO_PRICE"])
    | (clean["HI_PRICE"] < clean["OPEN_PRICE"])
    | (clean["HI_PRICE"] < clean["CLOSE_PRICE"])
    | (clean["LO_PRICE"] > clean["OPEN_PRICE"])
    | (clean["LO_PRICE"] > clean["CLOSE_PRICE"])
)

print("Price violations:", int(price_bad.sum()))

print("\n5. OPEN INTEREST")
oi = clean["OPEN_INT*"]
print("Minimum OI:", int(oi.min()))
print("Maximum OI:", int(oi.max()))
print("Fractional OI:", int((oi % 1 != 0).sum()))
print("Negative OI:", int((oi < 0).sum()))

print("\n6. INSTRUMENT COUNTS")
print(clean["INSTRUMENT"].value_counts().to_string())

print("\n7. EXPIRY COUNTS")
print(clean["EXP_DATE"].value_counts().sort_index().to_string())

print("\n8. AUDIT FILE")
print(audit_file.read_text(encoding="utf-8"))

print("\nVALIDATION INSPECTION COMPLETE")
print("No source or clean files were modified.")
