
from pathlib import Path
import sys
from datetime import datetime

import pandas as pd


# ============================================================
# PROJECT PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.paths import EXTRACT, CLEAN


SOURCE_FOLDER = (
    EXTRACT
    / "PR_latest_month_indices"
    / "PR231126"
)

PRIMARY_FILE = SOURCE_FOLDER / "pd23112026.csv"
VALIDATION_FILE = SOURCE_FOLDER / "pr23112026.csv"

OUTPUT_FOLDER = CLEAN / "PR_latest_month_indices"

OUTPUT_FILE = OUTPUT_FOLDER / "indices_20261123.csv"
AUDIT_FILE = OUTPUT_FOLDER / "indices_20261123_audit.txt"

TRADE_DATE = datetime.strptime("23112026", "%d%m%Y").date()


# ============================================================
# EXPECTED SOURCE SCHEMA
# ============================================================

EXPECTED_COLUMNS = [
    "MKT",
    "SERIES",
    "SYMBOL",
    "SECURITY",
    "PREV_CL_PR",
    "OPEN_PRICE",
    "HIGH_PRICE",
    "LOW_PRICE",
    "CLOSE_PRICE",
    "NET_TRDVAL",
    "NET_TRDQTY",
    "IND_SEC",
    "CORP_IND",
    "TRADES",
    "HI_52_WK",
    "LO_52_WK",
]

COMMON_COLUMNS = [
    "MKT",
    "SECURITY",
    "PREV_CL_PR",
    "OPEN_PRICE",
    "HIGH_PRICE",
    "LOW_PRICE",
    "CLOSE_PRICE",
    "NET_TRDVAL",
    "NET_TRDQTY",
    "IND_SEC",
    "CORP_IND",
    "TRADES",
    "HI_52_WK",
    "LO_52_WK",
]

NUMERIC_COLUMNS = [
    "PREV_CL_PR",
    "OPEN_PRICE",
    "HIGH_PRICE",
    "LOW_PRICE",
    "CLOSE_PRICE",
    "NET_TRDVAL",
    "NET_TRDQTY",
    "TRADES",
    "HI_52_WK",
    "LO_52_WK",
]

OHLC_COLUMNS = [
    "OPEN_PRICE",
    "HIGH_PRICE",
    "LOW_PRICE",
    "CLOSE_PRICE",
]


# ============================================================
# HELPERS
# ============================================================

def load_source(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Source file not found: {path}")

    return pd.read_csv(
        path,
        dtype="string",
        keep_default_na=False,
    )


def check_columns(df: pd.DataFrame, expected: list, filename: str):
    missing = [col for col in expected if col not in df.columns]

    if missing:
        raise ValueError(
            f"{filename}: Missing required columns: {missing}"
        )


def write_audit(lines: list):
    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

    with AUDIT_FILE.open("w", encoding="utf-8") as file:
        file.write("\n".join(lines))
        file.write("\n")


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 65)
    print(" ROLLOVERFORGE | INDICES LATEST MONTH CLEANER")
    print("=" * 65)

    print(f"Primary source   : {PRIMARY_FILE}")
    print(f"Validation source: {VALIDATION_FILE}")
    print(f"Trade date       : {TRADE_DATE}")

    # --------------------------------------------------------
    # 1. LOAD BOTH SOURCE FILES
    # --------------------------------------------------------

    pd_source = load_source(PRIMARY_FILE)
    pr_source = load_source(VALIDATION_FILE)

    check_columns(
        pd_source,
        EXPECTED_COLUMNS,
        PRIMARY_FILE.name,
    )

    check_columns(
        pr_source,
        COMMON_COLUMNS,
        VALIDATION_FILE.name,
    )

    print(f"\nPD source rows: {len(pd_source):,}")
    print(f"PR source rows: {len(pr_source):,}")

    # --------------------------------------------------------
    # 2. IDENTIFY INDEX RECORDS
    # --------------------------------------------------------

    index_mask = (
        pd_source["MKT"].str.strip().eq("Y")
    )

    indices = pd_source.loc[index_mask].copy()

    print(f"Index records selected: {len(indices):,}")

    if indices.empty:
        raise ValueError("No index records found using MKT = Y.")

    # --------------------------------------------------------
    # 3. VALIDATE INDEX NAMES
    # --------------------------------------------------------

    blank_names = indices["SECURITY"].str.strip().eq("")

    if blank_names.any():
        raise ValueError(
            f"Blank SECURITY names found: {int(blank_names.sum())}"
        )

    duplicate_names = indices[
        indices["SECURITY"].duplicated(keep=False)
    ]["SECURITY"].tolist()

    if duplicate_names:
        raise ValueError(
            f"Duplicate index names found: {duplicate_names}"
        )

    # --------------------------------------------------------
    # 4. VALIDATE REQUIRED OHLC VALUES
    # --------------------------------------------------------

    blank_ohlc = indices[OHLC_COLUMNS].apply(
        lambda col: col.str.strip().eq("")
    )

    blank_ohlc_count = int(blank_ohlc.any(axis=1).sum())

    if blank_ohlc_count:
        raise ValueError(
            f"Blank OHLC records found: {blank_ohlc_count}"
        )

    # --------------------------------------------------------
    # 5. CONVERT NUMERIC FIELDS
    # --------------------------------------------------------

    conversion_errors = {}

    for column in NUMERIC_COLUMNS:

        original = indices[column].copy()

        converted = pd.to_numeric(
            original.str.strip(),
            errors="coerce",
        )

        invalid_mask = (
            original.str.strip().ne("")
            & converted.isna()
        )

        if invalid_mask.any():
            conversion_errors[column] = int(invalid_mask.sum())

        indices[column] = converted

    if conversion_errors:
        raise ValueError(
            f"Numeric conversion errors: {conversion_errors}"
        )

    # --------------------------------------------------------
    # 6. INDEPENDENT VALIDATION AGAINST PR FILE
    # --------------------------------------------------------

    pr_indices = pr_source.loc[
        pr_source["MKT"].str.strip().eq("Y")
    ].copy()

    pd_compare = indices[COMMON_COLUMNS].copy()

    # Compare original text representations, before numeric conversion.
    pd_compare = pd_source.loc[
        pd_source["MKT"].str.strip().eq("Y"),
        COMMON_COLUMNS,
    ].copy()

    pr_compare = pr_indices[COMMON_COLUMNS].copy()

    pd_compare = (
        pd_compare
        .sort_values("SECURITY")
        .reset_index(drop=True)
    )

    pr_compare = (
        pr_compare
        .sort_values("SECURITY")
        .reset_index(drop=True)
    )

    validation_passed = pd_compare.equals(pr_compare)

    if not validation_passed:
        raise ValueError(
            "PD and PR index records do not match. "
            "No output file has been written."
        )

    # --------------------------------------------------------
    # 7. ADD TRADE DATE
    # --------------------------------------------------------

    indices.insert(
        0,
        "TRADE_DATE",
        TRADE_DATE.strftime("%Y-%m-%d"),
    )

    # --------------------------------------------------------
    # 8. OHLC ANOMALY CHECK
    # --------------------------------------------------------

    o = indices["OPEN_PRICE"]
    h = indices["HIGH_PRICE"]
    l = indices["LOW_PRICE"]
    c = indices["CLOSE_PRICE"]

    anomaly_mask = (
        (h < pd.concat([o, c], axis=1).max(axis=1))
        | (l > pd.concat([o, c], axis=1).min(axis=1))
        | (h < l)
    )

    anomalies = indices.loc[
        anomaly_mask,
        [
            "SECURITY",
            "OPEN_PRICE",
            "HIGH_PRICE",
            "LOW_PRICE",
            "CLOSE_PRICE",
        ],
    ]

    # --------------------------------------------------------
    # 9. SOURCE SECTION LABELS
    # --------------------------------------------------------

    section_mask = (
        pd_source["MKT"].str.strip().eq("")
        & pd_source["SERIES"].str.strip().eq("")
        & pd_source["SYMBOL"].str.strip().eq("")
    )

    section_labels = pd_source.loc[
        section_mask,
        "SECURITY",
    ].tolist()

    # --------------------------------------------------------
    # 10. SAVE CLEAN OUTPUT
    # --------------------------------------------------------

    OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

    indices.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    # --------------------------------------------------------
    # 11. AUDIT REPORT
    # --------------------------------------------------------

    audit_lines = [
        "ROLLOVERFORGE - INDICES CLEANING AUDIT",
        "=" * 55,
        f"Trade date                 : {TRADE_DATE}",
        f"Primary source             : {PRIMARY_FILE.name}",
        f"Validation source          : {VALIDATION_FILE.name}",
        "",
        f"PD source rows             : {len(pd_source)}",
        f"PR source rows             : {len(pr_source)}",
        f"Selected index rows        : {len(indices)}",
        f"Duplicate SECURITY names   : {len(duplicate_names)}",
        f"Blank OHLC rows            : {blank_ohlc_count}",
        f"PD vs PR validation        : {'PASS' if validation_passed else 'FAIL'}",
        f"OHLC anomaly rows          : {len(anomalies)}",
        f"Unclassified section labels: {len(section_labels)}",
        "",
        "OHLC ANOMALIES",
        "-" * 55,
    ]

    if anomalies.empty:
        audit_lines.append("No OHLC anomalies detected.")
    else:
        audit_lines.append(
            anomalies.to_string(index=False)
        )

    audit_lines.extend([
        "",
        "UNCLASSIFIED SOURCE SECTION LABELS",
        "-" * 55,
    ])

    if section_labels:
        audit_lines.extend(section_labels)
    else:
        audit_lines.append("None")

    audit_lines.extend([
        "",
        f"Clean output: {OUTPUT_FILE}",
        "Source files were not modified.",
    ])

    write_audit(audit_lines)

    # --------------------------------------------------------
    # 12. FINAL SUMMARY
    # --------------------------------------------------------

    print("\n" + "=" * 65)
    print(" CLEANING COMPLETED")
    print("=" * 65)

    print(f"Clean index rows : {len(indices):,}")
    print(f"PD vs PR check   : PASS")
    print(f"OHLC anomalies   : {len(anomalies):,}")
    print(f"Section labels   : {len(section_labels):,}")

    print(f"\nOutput CSV : {OUTPUT_FILE}")
    print(f"Audit file : {AUDIT_FILE}")

    print("\nSource files remain unchanged.")


if __name__ == "__main__":
    main()
