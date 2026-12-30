
from pathlib import Path
from datetime import datetime
import re
import sys

import numpy as np
import pandas as pd


# ============================================================
# PROJECT PATHS
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config.paths import EXTRACT, CLEAN


SOURCE_ROOT = EXTRACT / "PR_latest_month_indices"
CLEAN_FOLDER = CLEAN / "PR_latest_month_indices"


# ============================================================
# EXPECTED COLUMNS
# ============================================================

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
        date_text = (
            match.group(2)
            + match.group(3)
            + match.group(4)
        )

        try:
            trade_date = datetime.strptime(
                date_text,
                "%d%m%Y",
            ).date()

        except ValueError as exc:
            raise ValueError(
                f"Invalid date in source filename: {path}"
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

    latest_date = max(
        date for _, date in candidates.keys()
    )

    latest_candidates = {
        key: value
        for key, value in candidates.items()
        if key[1] == latest_date
    }

    if len(latest_candidates) != 1:
        raise RuntimeError(
            "Ambiguous latest source folders for date "
            f"{latest_date}: {len(latest_candidates)}"
        )

    (source_folder, selected_date), files = next(
        iter(latest_candidates.items())
    )

    pd_files = files["pd"]
    pr_files = files["pr"]

    if len(pd_files) != 1 or len(pr_files) != 1:
        raise RuntimeError(
            "Latest date does not have exactly one PD "
            "and one PR source file.\n"
            f"Date: {selected_date}\n"
            f"Folder: {source_folder}\n"
            f"PD files: {[p.name for p in pd_files]}\n"
            f"PR files: {[p.name for p in pr_files]}"
        )

    expected_folder = (
        "PR" + selected_date.strftime("%d%m%y")
    )

    if source_folder.name.upper() != expected_folder:
        raise RuntimeError(
            "Source folder date does not match filename date.\n"
            f"Expected: {expected_folder}\n"
            f"Actual: {source_folder.name}"
        )

    return (
        source_folder,
        pd_files[0],
        pr_files[0],
        selected_date,
    )


# ============================================================
# VALIDATION HELPERS
# ============================================================

def require_file(path: Path):

    if not path.is_file():
        raise FileNotFoundError(
            f"Missing file: {path}"
        )


def check_source_columns(df, filename):

    missing = [
        col for col in COMMON_COLUMNS
        if col not in df.columns
    ]

    if missing:
        raise ValueError(
            f"{filename}: Missing columns: {missing}"
        )


def compare_source_values(source, clean):

    source = (
        source[COMMON_COLUMNS]
        .sort_values("SECURITY")
        .reset_index(drop=True)
    )

    clean = (
        clean[COMMON_COLUMNS]
        .sort_values("SECURITY")
        .reset_index(drop=True)
    )

    if len(source) != len(clean):
        return False

    for column in COMMON_COLUMNS:

        if column in NUMERIC_COLUMNS:

            left = pd.to_numeric(
                source[column].astype("string").str.strip(),
                errors="coerce",
            ).to_numpy(dtype=float)

            right = pd.to_numeric(
                clean[column],
                errors="coerce",
            ).to_numpy(dtype=float)

            if not np.isclose(
                left,
                right,
                rtol=1e-12,
                atol=1e-12,
                equal_nan=True,
            ).all():
                return False

        else:

            left = (
                source[column]
                .astype("string")
                .str.strip()
                .fillna("")
                .to_numpy()
            )

            right = (
                clean[column]
                .astype("string")
                .str.strip()
                .fillna("")
                .to_numpy()
            )

            if not (left == right).all():
                return False

    return True


def audit_value(audit_text, field):

    pattern = re.compile(
        rf"^{re.escape(field)}\s*:\s*(.*?)\s*$",
        re.MULTILINE,
    )

    match = pattern.search(audit_text)

    if not match:
        return None

    return match.group(1).strip()


def numeric_conversion_valid(clean):

    errors = []

    for column in NUMERIC_COLUMNS:

        original = (
            clean[column]
            .astype("string")
            .str.strip()
        )

        converted = pd.to_numeric(
            original,
            errors="coerce",
        )

        invalid = (
            original.ne("")
            & converted.isna()
        )

        count = int(invalid.sum())

        if count:
            errors.append(
                f"{column}: {count}"
            )

    return len(errors) == 0, errors


# ============================================================
# MAIN VALIDATION
# ============================================================

def main():

    print("=" * 65)
    print(" ROLLOVERFORGE | INDICES INDEPENDENT VALIDATOR")
    print("=" * 65)

    # --------------------------------------------------------
    # 1. DISCOVER DATE AND FILES
    # --------------------------------------------------------

    (
        source_folder,
        pd_file,
        pr_file,
        trade_date,
    ) = discover_latest_source_pair()

    date_compact = trade_date.strftime("%Y%m%d")
    trade_date_text = trade_date.strftime("%Y-%m-%d")

    clean_file = (
        CLEAN_FOLDER
        / f"indices_{date_compact}.csv"
    )

    audit_file = (
        CLEAN_FOLDER
        / f"indices_{date_compact}_audit.txt"
    )

    print(f"\nSource folder : {source_folder}")
    print(f"PD source     : {pd_file}")
    print(f"PR source     : {pr_file}")
    print(f"Clean file    : {clean_file}")
    print(f"Audit file    : {audit_file}")
    print(f"Trade date    : {trade_date_text}")

    # --------------------------------------------------------
    # 2. REQUIRE ALL FILES
    # --------------------------------------------------------

    for path in [
        pd_file,
        pr_file,
        clean_file,
        audit_file,
    ]:
        require_file(path)

    # --------------------------------------------------------
    # 3. LOAD FILES
    # --------------------------------------------------------

    pd_source = pd.read_csv(
        pd_file,
        dtype="string",
        keep_default_na=False,
    )

    pr_source = pd.read_csv(
        pr_file,
        dtype="string",
        keep_default_na=False,
    )

    clean = pd.read_csv(
        clean_file,
        keep_default_na=False,
    )

    audit_text = audit_file.read_text(
        encoding="utf-8"
    )

    results = []

    def check(name, passed, detail=""):

        results.append(
            (name, bool(passed), detail)
        )

    # --------------------------------------------------------
    # 4. SOURCE SCHEMA
    # --------------------------------------------------------

    try:
        check_source_columns(
            pd_source,
            pd_file.name,
        )

        check_source_columns(
            pr_source,
            pr_file.name,
        )

        source_schema_valid = True
        source_schema_detail = "Required columns present"

    except ValueError as exc:

        source_schema_valid = False
        source_schema_detail = str(exc)

    check(
        "Source schemas",
        source_schema_valid,
        source_schema_detail,
    )

    if not source_schema_valid:
        raise SystemExit(
            "Cannot continue: source schema invalid."
        )

    # --------------------------------------------------------
    # 5. SOURCE FILTER
    # --------------------------------------------------------

    pd_indices = pd_source.loc[
        pd_source["MKT"].str.strip().eq("Y")
    ].copy()

    pr_indices = pr_source.loc[
        pr_source["MKT"].str.strip().eq("Y")
    ].copy()

    check(
        "PD index source count",
        len(pd_indices) > 0,
        f"Rows: {len(pd_indices)}",
    )

    check(
        "PR index source count",
        len(pr_indices) > 0,
        f"Rows: {len(pr_indices)}",
    )

    check(
        "PD and PR row counts",
        len(pd_indices) == len(pr_indices),
        f"PD: {len(pd_indices)}, PR: {len(pr_indices)}",
    )

    check(
        "Clean output row count",
        len(clean) == len(pd_indices),
        f"Source: {len(pd_indices)}, Clean: {len(clean)}",
    )

    # --------------------------------------------------------
    # 6. CLEAN SCHEMA
    # --------------------------------------------------------

    expected_clean_columns = (
        ["TRADE_DATE"] + list(pd_source.columns)
    )

    schema_valid = (
        list(clean.columns) == expected_clean_columns
    )

    check(
        "Clean output schema",
        schema_valid,
        "Column names and order checked",
    )

    # --------------------------------------------------------
    # 7. TRADE DATE
    # --------------------------------------------------------

    date_valid = (
        "TRADE_DATE" in clean.columns
        and clean["TRADE_DATE"]
        .astype(str)
        .eq(trade_date_text)
        .all()
    )

    check(
        "Trade date",
        date_valid,
        trade_date_text,
    )

    # --------------------------------------------------------
    # 8. PD SOURCE VS CLEAN
    # --------------------------------------------------------

    pd_match = compare_source_values(
        pd_indices,
        clean,
    )

    check(
        "PD source vs clean values",
        pd_match,
        "All common fields compared",
    )

    # --------------------------------------------------------
    # 9. PR SOURCE VS CLEAN
    # --------------------------------------------------------

    pr_match = compare_source_values(
        pr_indices,
        clean,
    )

    check(
        "PR source vs clean values",
        pr_match,
        "All common fields compared",
    )

    # --------------------------------------------------------
    # 10. UNIQUE INDEX NAMES
    # --------------------------------------------------------

    duplicate_count = int(
        clean["SECURITY"].duplicated().sum()
    )

    check(
        "Unique SECURITY names",
        duplicate_count == 0,
        f"Duplicates: {duplicate_count}",
    )

    # --------------------------------------------------------
    # 11. REQUIRED OHLC VALUES
    # --------------------------------------------------------

    blank_ohlc_mask = clean[
        OHLC_COLUMNS
    ].apply(
        lambda col: (
            col.isna()
            | col.astype("string").str.strip().eq("")
        )
    )

    blank_ohlc_count = int(
        blank_ohlc_mask.any(axis=1).sum()
    )

    check(
        "Complete OHLC values",
        blank_ohlc_count == 0,
        f"Blank rows: {blank_ohlc_count}",
    )

    # --------------------------------------------------------
    # 12. NUMERIC CONVERSION
    # --------------------------------------------------------

    numeric_valid, numeric_errors = (
        numeric_conversion_valid(clean)
    )

    check(
        "Numeric fields",
        numeric_valid,
        (
            "; ".join(numeric_errors)
            if numeric_errors
            else "All valid"
        ),
    )

    # --------------------------------------------------------
    # 13. OHLC CONSISTENCY
    # --------------------------------------------------------

    o = pd.to_numeric(
        clean["OPEN_PRICE"],
        errors="coerce",
    )

    h = pd.to_numeric(
        clean["HIGH_PRICE"],
        errors="coerce",
    )

    l = pd.to_numeric(
        clean["LOW_PRICE"],
        errors="coerce",
    )

    c = pd.to_numeric(
        clean["CLOSE_PRICE"],
        errors="coerce",
    )

    anomaly_mask = (
        (h < pd.concat([o, c], axis=1).max(axis=1))
        | (l > pd.concat([o, c], axis=1).min(axis=1))
        | (h < l)
    )

    anomaly_count = int(
        anomaly_mask.sum()
    )

    # An anomaly is reported, not silently corrected.
    # Its count must reconcile with the cleaner's audit.

    # --------------------------------------------------------
    # 14. AUDIT REPORT RECONCILIATION
    # --------------------------------------------------------

    audit_date = audit_value(
        audit_text,
        "Trade date",
    )

    audit_pd_count = audit_value(
        audit_text,
        "PD source rows",
    )

    audit_pr_count = audit_value(
        audit_text,
        "PR source rows",
    )

    audit_selected_count = audit_value(
        audit_text,
        "Selected index rows",
    )

    audit_anomaly_count = audit_value(
        audit_text,
        "OHLC anomaly rows",
    )

    audit_validation = audit_value(
        audit_text,
        "PD vs PR validation",
    )

    audit_primary = audit_value(
        audit_text,
        "Primary source",
    )

    audit_validation_file = audit_value(
        audit_text,
        "Validation source",
    )

    audit_checks = (
        audit_date == str(trade_date)
        and audit_pd_count == str(len(pd_source))
        and audit_pr_count == str(len(pr_source))
        and audit_selected_count == str(len(clean))
        and audit_anomaly_count == str(anomaly_count)
        and audit_validation == "PASS"
        and audit_primary == pd_file.name
        and audit_validation_file == pr_file.name
    )

    check(
        "Audit report reconciliation",
        audit_checks,
        (
            f"Date: {audit_date}; "
            f"Selected rows: {audit_selected_count}; "
            f"OHLC anomalies: {audit_anomaly_count}"
        ),
    )

    # --------------------------------------------------------
    # 15. FINAL REPORT
    # --------------------------------------------------------

    print("\nVALIDATION RESULTS")
    print("-" * 65)

    for name, passed, detail in results:

        status = (
            "PASS" if passed else "FAIL"
        )

        print(f"[{status}] {name}")

        if detail:
            print(f"       {detail}")

    passed_count = sum(
        passed for _, passed, _ in results
    )

    failed_count = (
        len(results) - passed_count
    )

    print("\n" + "=" * 65)
    print(f"Trade date   : {trade_date_text}")
    print(f"PD rows      : {len(pd_source):,}")
    print(f"PR rows      : {len(pr_source):,}")
    print(f"Index rows   : {len(pd_indices):,}")
    print(f"Clean rows   : {len(clean):,}")
    print(f"OHLC issues  : {anomaly_count}")
    print("-" * 65)
    print(f"Total checks : {len(results)}")
    print(f"Passed       : {passed_count}")
    print(f"Failed       : {failed_count}")

    if failed_count:

        print("\nVALIDATION FAILED")

        raise SystemExit(1)

    print("\nALL INDEX VALIDATION CHECKS PASSED")
    print("=" * 65)


if __name__ == "__main__":
    main()
