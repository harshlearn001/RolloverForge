
from pathlib import Path
from datetime import datetime
import re
import sys

import pandas as pd


# ============================================================
# PROJECT PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.paths import EXTRACT, CLEAN


SOURCE_ROOT = EXTRACT / "PR_latest_month_indices"
OUTPUT_FOLDER = CLEAN / "PR_latest_month_indices"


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
# SOURCE DISCOVERY
# ============================================================

def discover_latest_source_pair():
    """
    Discover the latest matching PD and PR files.

    Expected filename patterns:
        pdDDMMYYYY.csv
        prDDMMYYYY.csv

    Both files must be in the same directory.

    The latest date is selected from all discovered
    PD/PR candidates. If the latest date has an incomplete
    or ambiguous pair, the script stops.
    """

    if not SOURCE_ROOT.exists():
        raise FileNotFoundError(
            f"Source folder does not exist: {SOURCE_ROOT}"
        )

    pattern = re.compile(
        r"^(pd|pr)(\d{2})(\d{2})(\d{4})\.csv$",
        re.IGNORECASE,
    )

    candidates = {}

    for path in SOURCE_ROOT.rglob("*"):

        if not path.is_file():
            continue

        match = pattern.match(path.name)

        if not match:
            continue

        file_type = match.group(1).lower()
        day = match.group(2)
        month = match.group(3)
        year = match.group(4)

        date_text = f"{day}{month}{year}"

        try:
            trade_date = datetime.strptime(
                date_text,
                "%d%m%Y",
            ).date()

        except ValueError as exc:
            raise ValueError(
                f"Invalid trading date in filename: {path}"
            ) from exc

        key = (path.parent.resolve(), trade_date)

        if key not in candidates:
            candidates[key] = {
                "pd": [],
                "pr": [],
            }

        candidates[key][file_type].append(path)

    if not candidates:
        raise FileNotFoundError(
            "No matching PD/PR source files discovered."
        )

    # Latest date across all discovered PD/PR candidates.
    latest_date = max(
        date for _, date in candidates.keys()
    )

    latest_candidates = {
        key: value
        for key, value in candidates.items()
        if key[1] == latest_date
    }

    # A single unambiguous pair must exist.
    if len(latest_candidates) != 1:
        raise RuntimeError(
            "Ambiguous latest trading-date source folders. "
            f"Date: {latest_date}. "
            f"Folders found: {len(latest_candidates)}"
        )

    (source_folder, selected_date), files = next(
        iter(latest_candidates.items())
    )

    pd_files = files["pd"]
    pr_files = files["pr"]

    if len(pd_files) != 1 or len(pr_files) != 1:
        raise RuntimeError(
            "Latest trading date does not have exactly "
            "one PD file and one PR file.\n"
            f"Date: {selected_date}\n"
            f"Folder: {source_folder}\n"
            f"PD files: {[p.name for p in pd_files]}\n"
            f"PR files: {[p.name for p in pr_files]}"
        )

    primary_file = pd_files[0]
    validation_file = pr_files[0]

    # Confirm the expected folder date, when using PRDDMMYY.
    expected_folder = (
        "PR" + selected_date.strftime("%d%m%y")
    )

    if source_folder.name.upper() != expected_folder:
        raise RuntimeError(
            "Source folder date does not match filename date.\n"
            f"Expected folder: {expected_folder}\n"
            f"Actual folder: {source_folder.name}"
        )

    return (
        source_folder,
        primary_file,
        validation_file,
        selected_date,
    )


# ============================================================
# HELPERS
# ============================================================

def load_source(path: Path) -> pd.DataFrame:

    if not path.exists():
        raise FileNotFoundError(
            f"Source file not found: {path}"
        )

    return pd.read_csv(
        path,
        dtype="string",
        keep_default_na=False,
    )


def check_columns(
    df: pd.DataFrame,
    expected: list,
    filename: str,
):

    missing = [
        col for col in expected
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"{filename}: Missing required columns: {missing}"
        )


def write_audit(
    lines: list,
    audit_file: Path,
):

    OUTPUT_FOLDER.mkdir(
        parents=True,
        exist_ok=True,
    )

    with audit_file.open(
        "w",
        encoding="utf-8",
    ) as file:

        file.write("\n".join(lines))
        file.write("\n")


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 65)
    print(" ROLLOVERFORGE | INDICES LATEST MONTH CLEANER")
    print("=" * 65)

    # --------------------------------------------------------
    # 1. DISCOVER LATEST SOURCE PAIR
    # --------------------------------------------------------

    (
        source_folder,
        primary_file,
        validation_file,
        trade_date,
    ) = discover_latest_source_pair()

    date_compact = trade_date.strftime("%Y%m%d")

    output_file = (
        OUTPUT_FOLDER
        / f"indices_{date_compact}.csv"
    )

    audit_file = (
        OUTPUT_FOLDER
        / f"indices_{date_compact}_audit.txt"
    )

    print(f"\nSource folder   : {source_folder}")
    print(f"Primary source  : {primary_file}")
    print(f"Validation file : {validation_file}")
    print(f"Trade date      : {trade_date}")

    # --------------------------------------------------------
    # 2. LOAD BOTH SOURCE FILES
    # --------------------------------------------------------

    pd_source = load_source(primary_file)
    pr_source = load_source(validation_file)

    check_columns(
        pd_source,
        EXPECTED_COLUMNS,
        primary_file.name,
    )

    check_columns(
        pr_source,
        COMMON_COLUMNS,
        validation_file.name,
    )

    print(f"\nPD source rows: {len(pd_source):,}")
    print(f"PR source rows: {len(pr_source):,}")

    # --------------------------------------------------------
    # 3. IDENTIFY INDEX RECORDS
    # --------------------------------------------------------

    index_mask = (
        pd_source["MKT"].str.strip().eq("Y")
    )

    indices = pd_source.loc[
        index_mask
    ].copy()

    print(
        f"Index records selected: {len(indices):,}"
    )

    if indices.empty:
        raise ValueError(
            "No index records found using MKT = Y."
        )

    # --------------------------------------------------------
    # 4. VALIDATE INDEX NAMES
    # --------------------------------------------------------

    blank_names = (
        indices["SECURITY"].str.strip().eq("")
    )

    if blank_names.any():
        raise ValueError(
            "Blank SECURITY names found: "
            f"{int(blank_names.sum())}"
        )

    duplicate_names = indices[
        indices["SECURITY"].duplicated(keep=False)
    ]["SECURITY"].tolist()

    if duplicate_names:
        raise ValueError(
            "Duplicate index names found: "
            f"{duplicate_names}"
        )

    # --------------------------------------------------------
    # 5. VALIDATE REQUIRED OHLC VALUES
    # --------------------------------------------------------

    blank_ohlc = indices[OHLC_COLUMNS].apply(
        lambda col: col.str.strip().eq("")
    )

    blank_ohlc_count = int(
        blank_ohlc.any(axis=1).sum()
    )

    if blank_ohlc_count:
        raise ValueError(
            "Blank OHLC records found: "
            f"{blank_ohlc_count}"
        )

    # --------------------------------------------------------
    # 6. CONVERT NUMERIC FIELDS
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
            conversion_errors[column] = int(
                invalid_mask.sum()
            )

        indices[column] = converted

    if conversion_errors:
        raise ValueError(
            "Numeric conversion errors: "
            f"{conversion_errors}"
        )

    # --------------------------------------------------------
    # 7. INDEPENDENT VALIDATION AGAINST PR FILE
    # --------------------------------------------------------

    pr_indices = pr_source.loc[
        pr_source["MKT"].str.strip().eq("Y")
    ].copy()

    # Compare original text representations before conversion.
    pd_compare = pd_source.loc[
        pd_source["MKT"].str.strip().eq("Y"),
        COMMON_COLUMNS,
    ].copy()

    pr_compare = pr_indices[
        COMMON_COLUMNS
    ].copy()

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

    validation_passed = pd_compare.equals(
        pr_compare
    )

    if not validation_passed:
        raise ValueError(
            "PD and PR index records do not match. "
            "No output file has been written."
        )

    # --------------------------------------------------------
    # 8. ADD TRADE DATE
    # --------------------------------------------------------

    indices.insert(
        0,
        "TRADE_DATE",
        trade_date.strftime("%Y-%m-%d"),
    )

    # --------------------------------------------------------
    # 9. OHLC ANOMALY CHECK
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
    # 10. SOURCE SECTION LABELS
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
    # 11. SAVE CLEAN OUTPUT
    # --------------------------------------------------------

    OUTPUT_FOLDER.mkdir(
        parents=True,
        exist_ok=True,
    )

    indices.to_csv(
        output_file,
        index=False,
        encoding="utf-8-sig",
    )

    # --------------------------------------------------------
    # 12. AUDIT REPORT
    # --------------------------------------------------------

    audit_lines = [
        "ROLLOVERFORGE - INDICES CLEANING AUDIT",
        "=" * 55,
        f"Trade date                 : {trade_date}",
        f"Source folder              : {source_folder.name}",
        f"Primary source             : {primary_file.name}",
        f"Validation source          : {validation_file.name}",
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
        audit_lines.append(
            "No OHLC anomalies detected."
        )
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
        f"Clean output: {output_file}",
        "Source files were not modified.",
    ])

    write_audit(
        audit_lines,
        audit_file,
    )

    # --------------------------------------------------------
    # 13. FINAL SUMMARY
    # --------------------------------------------------------

    print("\n" + "=" * 65)
    print(" CLEANING COMPLETED")
    print("=" * 65)

    print(f"Trade date       : {trade_date}")
    print(f"Clean index rows : {len(indices):,}")
    print("PD vs PR check   : PASS")
    print(f"OHLC anomalies   : {len(anomalies):,}")
    print(f"Section labels   : {len(section_labels):,}")

    print(f"\nOutput CSV : {output_file}")
    print(f"Audit file : {audit_file}")

    print("\nSource files remain unchanged.")
    print("\nINDICES CLEANING COMPLETED SUCCESSFULLY")


if __name__ == "__main__":
    main()
