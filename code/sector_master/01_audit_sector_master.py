from pathlib import Path
import re
import sys

import pandas as pd


# ============================================================
# ROLLOVERFORGE | SECTOR MASTER AUDIT
#
# Purpose:
#   Compare the supplied sector master with the actual
#   final rollover report.
#
# Source files are read-only.
# No financial calculations are performed.
# Existing output is never overwritten.
#
# Project placement:
#   code/sector_master/01_audit_sector_master.py
# ============================================================


# ------------------------------------------------------------
# SECTION 1: PROJECT PATHS
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

FEATURES_DIR = (
    PROJECT_ROOT
    / "data"
    / "November_sheet_data"
    / "05_ROLLOVER_FEATURES"
)

REFERENCE_DIR = PROJECT_ROOT / "data" / "reference"

SECTOR_FILE = REFERENCE_DIR / "Sector_Master_corrected_v1.csv"
INDEX_FILE = REFERENCE_DIR / "index_master.csv"

OUTPUT_DIR = REFERENCE_DIR / "reports"


# ------------------------------------------------------------
# SECTION 2: DYNAMIC FINAL REPORT DISCOVERY
# ------------------------------------------------------------

def discover_latest_final_report() -> tuple[Path, str]:

    if not FEATURES_DIR.is_dir():
        raise FileNotFoundError(
            f"Features directory not found: {FEATURES_DIR}"
        )

    # Support both current and older final-report naming styles.
    patterns = [
        "01_final_rollover_report_*.csv",
        "final_rollover_report_*.csv",
    ]

    candidates = {}

    for pattern in patterns:
        for path in FEATURES_DIR.glob(pattern):

            match = re.search(
                r"(\d{8})",
                path.stem
            )

            if not match:
                continue

            date_text = match.group(1)

            try:
                report_date = pd.to_datetime(
                    date_text,
                    format="%Y%m%d",
                    errors="raise"
                )
            except ValueError:
                continue

            candidates[path.resolve()] = report_date

    if not candidates:
        raise FileNotFoundError(
            "No date-stamped final rollover report found."
        )

    latest_date = max(candidates.values())

    latest_candidates = [
        path
        for path, report_date in candidates.items()
        if report_date == latest_date
    ]

    # Never silently choose between TEST and production reports.
    if len(latest_candidates) != 1:
        raise RuntimeError(
            "Multiple final rollover reports found for the latest date "
            f"{latest_date:%Y-%m-%d}:\n"
            + "\n".join(str(path) for path in latest_candidates)
            + "\nPlease resolve the ambiguity before proceeding."
        )

    selected_file = latest_candidates[0]

    # Preserve suffixes such as CA_TEST.
    suffix_match = re.search(
        r"\d{8}(.*)$",
        selected_file.stem
    )

    report_suffix = (
        suffix_match.group(1).strip("_")
        if suffix_match
        else ""
    )

    return selected_file, report_suffix


# ------------------------------------------------------------
# SECTION 3: SYMBOL NORMALIZATION
# ------------------------------------------------------------

def normalize_symbols(series: pd.Series) -> pd.Series:

    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace({
            "": pd.NA,
            "NAN": pd.NA,
            "NONE": pd.NA,
        })
    )


# ------------------------------------------------------------
# SECTION 4: COMMON FILE READER
# ------------------------------------------------------------

def load_file(
    path: Path,
    required: set[str]
) -> pd.DataFrame:

    if not path.is_file():
        raise FileNotFoundError(path)

    df = pd.read_csv(
        path,
        dtype="string",
        low_memory=False,
    )

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"{path.name}: missing columns {sorted(missing)}"
        )

    return df


# ------------------------------------------------------------
# SECTION 5: MAIN AUDIT
# ------------------------------------------------------------

def main() -> int:

    print("=" * 72)
    print("ROLLOVERFORGE | SECTOR MASTER RECONCILIATION")
    print("=" * 72)

    try:

        # Discover the latest final rollover report.
        final_report, report_suffix = (
            discover_latest_final_report()
        )

        report_date_match = re.search(
            r"(\d{8})",
            final_report.stem
        )

        report_date = pd.to_datetime(
            report_date_match.group(1),
            format="%Y%m%d"
        )

        date_suffix = report_date.strftime("%Y%m%d")

        # Dynamic output filename.
        output_suffix = (
            f"_{report_suffix}"
            if report_suffix
            else ""
        )

        output_file = (
            OUTPUT_DIR
            / f"sector_master_reconciliation_{date_suffix}"
              f"{output_suffix}.csv"
        )

        print("\nSELECTED INPUT:")
        print("Final report:", final_report)
        print("Report date :", report_date.date())

        print("\nLoading reference files...")

        report = load_file(
            final_report,
            {"SYMBOL"}
        )

        sector = load_file(
            SECTOR_FILE,
            {
                "SYMBOL",
                "SECTOR",
                "INDUSTRY",
                "CLASSIFICATION_STATUS",
            }
        )

        indices = load_file(
            INDEX_FILE,
            {
                "SYMBOL",
                "INDEX_CATEGORY",
                "ASSET_TYPE",
            }
        )

        # REVIEW_NOTE is optional.
        if "REVIEW_NOTE" not in sector.columns:
            sector["REVIEW_NOTE"] = pd.NA

        # Normalize symbols.
        report["SYMBOL"] = normalize_symbols(
            report["SYMBOL"]
        )

        sector["SYMBOL"] = normalize_symbols(
            sector["SYMBOL"]
        )

        indices["SYMBOL"] = normalize_symbols(
            indices["SYMBOL"]
        )

        # Validate blank symbols.
        if report["SYMBOL"].isna().any():
            raise ValueError(
                "Blank symbols found in final rollover report."
            )

        if sector["SYMBOL"].isna().any():
            raise ValueError(
                "Blank symbols found in sector master."
            )

        if indices["SYMBOL"].isna().any():
            raise ValueError(
                "Blank symbols found in index master."
            )

        # Validate duplicate symbols.
        if report["SYMBOL"].duplicated().any():
            raise ValueError(
                "Duplicate symbols in final rollover report."
            )

        if sector["SYMBOL"].duplicated().any():

            dupes = sector.loc[
                sector["SYMBOL"].duplicated(False),
                "SYMBOL"
            ].tolist()

            raise ValueError(
                f"Duplicate sector assignments: {dupes}"
            )

        if indices["SYMBOL"].duplicated().any():
            raise ValueError(
                "Duplicate symbols in index master."
            )

        # Build symbol universes.
        report_symbols = set(
            report["SYMBOL"].dropna()
        )

        sector_symbols = set(
            sector["SYMBOL"].dropna()
        )

        index_symbols = set(
            indices["SYMBOL"].dropna()
        )

        # Index symbols must remain separate.
        overlap = report_symbols & index_symbols

        if overlap:
            raise ValueError(
                "Index symbols must not be in the equity stock universe: "
                + ", ".join(sorted(overlap))
            )

        # Reconcile current stock universe against sector master.
        merged = report[["SYMBOL"]].merge(
            sector[
                [
                    "SYMBOL",
                    "SECTOR",
                    "INDUSTRY",
                    "CLASSIFICATION_STATUS",
                    "REVIEW_NOTE",
                ]
            ],
            on="SYMBOL",
            how="outer",
            indicator=True,
            validate="one_to_one",
        )

        merged["AUDIT_STATUS"] = merged["_merge"].map({
            "both": "CLASSIFIED",
            "left_only": "UNCLASSIFIED_CURRENT_STOCK",
            "right_only": "MASTER_SYMBOL_NOT_IN_CURRENT_UNIVERSE",
        }).astype("string")

        # A symbol can exist in the master but still need a manual review.
        review_mask = (
            merged["_merge"].eq("both")
            & merged["CLASSIFICATION_STATUS"].str.strip().str.upper().eq("REVIEW")
        )
        merged.loc[
            review_mask,
            "AUDIT_STATUS"
        ] = "CLASSIFICATION_REVIEW_REQUIRED"

        merged = (
            merged
            .drop(columns="_merge")
            .sort_values(
                ["AUDIT_STATUS", "SECTOR", "SYMBOL"],
                na_position="last",
            )
            .reset_index(drop=True)
        )

        # Calculate reconciliation counts.
        classified = len(
            report_symbols & sector_symbols
        )

        unclassified = len(
            report_symbols - sector_symbols
        )

        extra_master = len(
            sector_symbols - report_symbols
        )

        review_count = int(
            sector.loc[
                sector["CLASSIFICATION_STATUS"].eq("REVIEW"),
                "SYMBOL",
            ]
            .isin(report_symbols)
            .sum()
        )

        # Do not overwrite an existing audit.
        OUTPUT_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        # Preserve every previous audit. If the base filename exists,
        # create the next available versioned filename instead.
        if output_file.exists():
            base_stem = output_file.stem
            version = 2

            while True:
                candidate = output_file.with_name(
                    f"{base_stem}_v{version}{output_file.suffix}"
                )
                if not candidate.exists():
                    output_file = candidate
                    break
                version += 1

        merged.to_csv(
            output_file,
            index=False,
            encoding="utf-8-sig",
        )

        # Display results.
        print("\nRECONCILIATION RESULTS:")
        print("Sector Master policy  : Broader permanent reference master")
        print("Extra master symbols  : Allowed; retained in the audit")

        print(
            f"Current stock universe : {len(report_symbols)}"
        )

        print(
            f"Sector master records  : {len(sector_symbols)}"
        )

        print(
            f"Classified stocks      : {classified}"
        )

        print(
            f"Unclassified stocks    : {unclassified}"
        )

        print(
            f"Extra master symbols   : {extra_master}"
        )

        print(
            f"Manual review flags    : {review_count}"
        )

        print(
            f"Separate index records : {len(index_symbols)}"
        )

        if unclassified:

            print("\nUNCLASSIFIED CURRENT STOCKS:")

            print(
                merged.loc[
                    merged["AUDIT_STATUS"].eq(
                        "UNCLASSIFIED_CURRENT_STOCK"
                    ),
                    ["SYMBOL", "AUDIT_STATUS"],
                ].to_string(index=False)
            )

        if review_count:

            print("\nCURRENT STOCKS REQUIRING CLASSIFICATION REVIEW:")

            print(
                merged.loc[
                    merged["AUDIT_STATUS"].eq(
                        "CLASSIFICATION_REVIEW_REQUIRED"
                    ),
                    ["SYMBOL", "SECTOR", "INDUSTRY", "CLASSIFICATION_STATUS", "REVIEW_NOTE"],
                ].to_string(index=False)
            )

        if extra_master:

            print("\nMASTER SYMBOLS NOT IN CURRENT UNIVERSE:")

            print(
                merged.loc[
                    merged["AUDIT_STATUS"].eq(
                        "MASTER_SYMBOL_NOT_IN_CURRENT_UNIVERSE"
                    ),
                    ["SYMBOL", "SECTOR", "INDUSTRY"],
                ].to_string(index=False)
            )

        print("\nRECONCILIATION SAVED:", output_file)
        print("SOURCE FILES: NOT MODIFIED")
        if unclassified:
            print("AUDIT: COMPLETED WITH UNCLASSIFIED CURRENT STOCKS")
        elif review_count:
            print("AUDIT: COMPLETED WITH MANUAL REVIEW FLAGS")
        else:
            print("AUDIT: COMPLETED")

        return 0

    except Exception as exc:

        print("\n[ERROR]", exc)

        return 1


# ------------------------------------------------------------
# SECTION 6: ENTRY POINT
# ------------------------------------------------------------

if __name__ == "__main__":
    sys.exit(main())
