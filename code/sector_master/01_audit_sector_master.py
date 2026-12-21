from pathlib import Path
import sys
import pandas as pd

# ============================================================
# ROLLOVERFORGE | SECTOR MASTER AUDIT
#
# Compares the supplied sector master with the actual 218-stock
# final rollover report. It does not change either source file.
#
# Project placement:
#   code/sector_master/01_audit_sector_master.py
#
# Data placement:
#   data/reference/sector_master.csv
#   data/reference/index_master.csv
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

FINAL_REPORT = (
    PROJECT_ROOT / "data" / "November_sheet_data"
    / "05_ROLLOVER_FEATURES"
    / "final_rollover_report_20261123.csv"
)

REFERENCE_DIR = PROJECT_ROOT / "data" / "reference"
SECTOR_FILE = REFERENCE_DIR / "sector_master.csv"
INDEX_FILE = REFERENCE_DIR / "index_master.csv"

OUTPUT_DIR = REFERENCE_DIR / "reports"
OUTPUT_FILE = OUTPUT_DIR / "sector_master_reconciliation_20261123.csv"


def normalize_symbols(series: pd.Series) -> pd.Series:
    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace({"": pd.NA, "NAN": pd.NA, "NONE": pd.NA})
    )


def load_file(path: Path, required: set[str]) -> pd.DataFrame:
    if not path.is_file():
        raise FileNotFoundError(path)
    df = pd.read_csv(path, dtype="string", low_memory=False)
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"{path.name}: missing columns {sorted(missing)}")
    return df


def main() -> int:
    print("=" * 72)
    print("ROLLOVERFORGE | SECTOR MASTER RECONCILIATION")
    print("=" * 72)

    try:
        report = load_file(FINAL_REPORT, {"SYMBOL"})
        sector = load_file(
            SECTOR_FILE,
            {"SYMBOL", "SECTOR", "INDUSTRY", "CLASSIFICATION_STATUS"},
        )
        indices = load_file(INDEX_FILE, {"SYMBOL", "INDEX_CATEGORY", "ASSET_TYPE"})

        report["SYMBOL"] = normalize_symbols(report["SYMBOL"])
        sector["SYMBOL"] = normalize_symbols(sector["SYMBOL"])
        indices["SYMBOL"] = normalize_symbols(indices["SYMBOL"])

        if report["SYMBOL"].isna().any():
            raise ValueError("Blank symbols found in final rollover report.")
        if sector["SYMBOL"].isna().any():
            raise ValueError("Blank symbols found in sector master.")
        if indices["SYMBOL"].isna().any():
            raise ValueError("Blank symbols found in index master.")

        if report["SYMBOL"].duplicated().any():
            raise ValueError("Duplicate symbols in final rollover report.")
        if sector["SYMBOL"].duplicated().any():
            dupes = sector.loc[sector["SYMBOL"].duplicated(False), "SYMBOL"].tolist()
            raise ValueError(f"Duplicate sector assignments: {dupes}")
        if indices["SYMBOL"].duplicated().any():
            raise ValueError("Duplicate symbols in index master.")

        report_symbols = set(report["SYMBOL"].dropna())
        sector_symbols = set(sector["SYMBOL"].dropna())
        index_symbols = set(indices["SYMBOL"].dropna())

        overlap = report_symbols & index_symbols
        if overlap:
            raise ValueError(
                "Index symbols must not be in the equity stock universe: "
                + ", ".join(sorted(overlap))
            )

        merged = report[["SYMBOL"]].merge(
            sector[["SYMBOL", "SECTOR", "INDUSTRY", "CLASSIFICATION_STATUS", "REVIEW_NOTE"]],
            on="SYMBOL",
            how="outer",
            indicator=True,
            validate="one_to_one",
        )

        merged["AUDIT_STATUS"] = merged["_merge"].map({
            "both": "CLASSIFIED",
            "left_only": "UNCLASSIFIED_CURRENT_STOCK",
            "right_only": "MASTER_SYMBOL_NOT_IN_CURRENT_UNIVERSE",
        })
        merged = merged.drop(columns="_merge").sort_values(
            ["AUDIT_STATUS", "SECTOR", "SYMBOL"],
            na_position="last",
        ).reset_index(drop=True)

        classified = len(report_symbols & sector_symbols)
        unclassified = len(report_symbols - sector_symbols)
        extra_master = len(sector_symbols - report_symbols)
        review_count = int(
            sector.loc[
                sector["CLASSIFICATION_STATUS"].eq("REVIEW"), "SYMBOL"
            ].isin(report_symbols).sum()
        )

        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        merged.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")

        print(f"Current stock universe : {len(report_symbols)}")
        print(f"Sector master records  : {len(sector_symbols)}")
        print(f"Classified stocks      : {classified}")
        print(f"Unclassified stocks    : {unclassified}")
        print(f"Extra master symbols   : {extra_master}")
        print(f"Manual review flags    : {review_count}")
        print(f"Separate index records : {len(index_symbols)}")

        if unclassified:
            print("\nUNCLASSIFIED CURRENT STOCKS:")
            print(
                merged.loc[
                    merged["AUDIT_STATUS"].eq("UNCLASSIFIED_CURRENT_STOCK"),
                    ["SYMBOL", "AUDIT_STATUS"],
                ].to_string(index=False)
            )

        if extra_master:
            print("\nMASTER SYMBOLS NOT IN CURRENT UNIVERSE:")
            print(
                merged.loc[
                    merged["AUDIT_STATUS"].eq("MASTER_SYMBOL_NOT_IN_CURRENT_UNIVERSE"),
                    ["SYMBOL", "SECTOR", "INDUSTRY"],
                ].to_string(index=False)
            )

        print("\nRECONCILIATION SAVED:", OUTPUT_FILE)
        print("SOURCE FILES: NOT MODIFIED")
        print("AUDIT: COMPLETED")
        return 0

    except Exception as exc:
        print("\n[ERROR]", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
