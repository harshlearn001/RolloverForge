
from pathlib import Path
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


SOURCE_FOLDER = (
    EXTRACT
    / "PR_previous_month_indices"
    / "PR271026"
)

CLEAN_FOLDER = CLEAN / "PR_previous_month_indices"

PD_FILE = SOURCE_FOLDER / "pd27102026.csv"
PR_FILE = SOURCE_FOLDER / "pr27102026.csv"

CLEAN_FILE = CLEAN_FOLDER / "indices_20261027.csv"
AUDIT_FILE = CLEAN_FOLDER / "indices_20261027_audit.txt"

TRADE_DATE = "2026-10-27"
EXPECTED_ROWS = 139


# ============================================================
# COLUMNS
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


# ============================================================
# HELPERS
# ============================================================

def require_file(path: Path):

    if not path.exists():
        raise FileNotFoundError(f"Missing file: {path}")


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


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 65)
    print(" ROLLOVERFORGE | INDICES PREVIOUS MONTH VALIDATOR")
    print("=" * 65)

    for path in [PD_FILE, PR_FILE, CLEAN_FILE, AUDIT_FILE]:
        require_file(path)

    pd_source = pd.read_csv(
        PD_FILE,
        dtype="string",
        keep_default_na=False,
    )

    pr_source = pd.read_csv(
        PR_FILE,
        dtype="string",
        keep_default_na=False,
    )

    clean = pd.read_csv(
        CLEAN_FILE,
        keep_default_na=False,
    )

    audit_text = AUDIT_FILE.read_text(encoding="utf-8")

    results = []

    def check(name, passed, detail=""):
        results.append((name, bool(passed), detail))

    # --------------------------------------------------------
    # 1. SOURCE FILTER
    # --------------------------------------------------------

    pd_indices = pd_source.loc[
        pd_source["MKT"].str.strip().eq("Y")
    ].copy()

    pr_indices = pr_source.loc[
        pr_source["MKT"].str.strip().eq("Y")
    ].copy()

    check(
        "PD index source count",
        len(pd_indices) == EXPECTED_ROWS,
        f"Rows: {len(pd_indices)}",
    )

    check(
        "PR index source count",
        len(pr_indices) == EXPECTED_ROWS,
        f"Rows: {len(pr_indices)}",
    )

    check(
        "Clean output row count",
        len(clean) == EXPECTED_ROWS,
        f"Rows: {len(clean)}",
    )

    # --------------------------------------------------------
    # 2. SCHEMA
    # --------------------------------------------------------

    expected_clean_columns = [
        "TRADE_DATE"
    ] + list(pd_source.columns)

    check(
        "Clean output schema",
        list(clean.columns) == expected_clean_columns,
        "Column order and names checked",
    )

    # --------------------------------------------------------
    # 3. TRADE DATE
    # --------------------------------------------------------

    date_valid = (
        "TRADE_DATE" in clean.columns
        and clean["TRADE_DATE"].astype(str).eq(TRADE_DATE).all()
    )

    check(
        "Trade date",
        date_valid,
        TRADE_DATE,
    )

    # --------------------------------------------------------
    # 4. SOURCE VALUE COMPARISON
    # --------------------------------------------------------

    check(
        "PD source vs clean values",
        compare_source_values(pd_indices, clean),
        "All common fields checked",
    )

    check(
        "PR source vs clean values",
        compare_source_values(pr_indices, clean),
        "All common fields checked",
    )

    # --------------------------------------------------------
    # 5. UNIQUE INDEX NAMES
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
    # 6. COMPLETE OHLC VALUES
    # --------------------------------------------------------

    ohlc_columns = [
        "OPEN_PRICE",
        "HIGH_PRICE",
        "LOW_PRICE",
        "CLOSE_PRICE",
    ]

    blank_ohlc = int(
        clean[ohlc_columns].isna().any(axis=1).sum()
    )

    check(
        "Complete OHLC values",
        blank_ohlc == 0,
        f"Blank rows: {blank_ohlc}",
    )

    # --------------------------------------------------------
    # 7. NUMERIC FIELDS
    # --------------------------------------------------------

    numeric_valid = True
    numeric_details = []

    for column in NUMERIC_COLUMNS:

        converted = pd.to_numeric(
            clean[column],
            errors="coerce",
        )

        invalid = int(
            (
                clean[column].notna()
                & converted.isna()
            ).sum()
        )

        if invalid:
            numeric_valid = False
            numeric_details.append(
                f"{column}: {invalid}"
            )

    check(
        "Numeric fields",
        numeric_valid,
        "; ".join(numeric_details)
        if numeric_details else "All valid",
    )

    # --------------------------------------------------------
    # 8. OHLC CONSISTENCY
    # --------------------------------------------------------

    o = pd.to_numeric(clean["OPEN_PRICE"], errors="coerce")
    h = pd.to_numeric(clean["HIGH_PRICE"], errors="coerce")
    l = pd.to_numeric(clean["LOW_PRICE"], errors="coerce")
    c = pd.to_numeric(clean["CLOSE_PRICE"], errors="coerce")

    anomaly_mask = (
        (h < pd.concat([o, c], axis=1).max(axis=1))
        | (l > pd.concat([o, c], axis=1).min(axis=1))
        | (h < l)
    )

    anomaly_count = int(anomaly_mask.sum())

    check(
        "OHLC consistency",
        anomaly_count == 0,
        f"Anomalies: {anomaly_count}",
    )

    # --------------------------------------------------------
    # 9. AUDIT REPORT
    # --------------------------------------------------------

    audit_valid = (
        "PD vs PR validation        : PASS" in audit_text
        and "Selected index rows        : 139" in audit_text
        and "OHLC anomaly rows          : 0" in audit_text
    )

    check(
        "Audit report",
        audit_valid,
        "Expected audit entries checked",
    )

    # --------------------------------------------------------
    # 10. FINAL REPORT
    # --------------------------------------------------------

    print("\nVALIDATION RESULTS")
    print("-" * 65)

    for name, passed, detail in results:

        status = "PASS" if passed else "FAIL"

        print(f"[{status}] {name}")

        if detail:
            print(f"       {detail}")

    passed_count = sum(
        passed for _, passed, _ in results
    )

    failed_count = len(results) - passed_count

    print("\n" + "=" * 65)
    print(f"Total checks : {len(results)}")
    print(f"Passed       : {passed_count}")
    print(f"Failed       : {failed_count}")

    if failed_count:
        print("\nVALIDATION FAILED")
        raise SystemExit(1)

    print("\nALL PREVIOUS MONTH INDEX VALIDATION CHECKS PASSED")
    print("=" * 65)


if __name__ == "__main__":
    main()
