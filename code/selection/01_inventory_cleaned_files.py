
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path
from collections import Counter


# ============================================================
# ROLLOVERFORGE | CLEANED DATA INVENTORY
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = PROJECT_ROOT / "data" / "November_sheet_data"
CLEAN_ROOT = DATA_ROOT / "03_CLEAN"

SELECTION_ROOT = DATA_ROOT / "04_SELECTION"
MANIFEST_DIR = SELECTION_ROOT / "manifests"

OUTPUT_FILE = MANIFEST_DIR / "cleaned_file_inventory.csv"


EXPECTED_COUNTS = {
    "CM_latest_month_stock": 1,
    "CM_previous_month_stock": 1,
    "FO_last_six_month": 6,
    "FO_latest_month": 1,
    "PR_latest_month_indices": 1,
    "PR_previous_month_indices": 1,
}


def extract_date(filename: str) -> str:
    """Extract an eight-digit date token from a filename."""
    match = re.search(r"20\d{6}", filename)
    return match.group(0) if match else ""


def inspect_csv(file_path: Path) -> dict:
    """Read a CSV safely and return its inventory details."""

    result = {
        "dataset": "",
        "file_name": file_path.name,
        "trade_date_token": extract_date(file_path.name),
        "relative_source_path": file_path.relative_to(
            PROJECT_ROOT
        ).as_posix(),
        "row_count": 0,
        "column_count": 0,
        "columns": "",
        "duplicate_columns": "",
        "status": "PASS",
        "error": "",
    }

    relative_path = file_path.relative_to(CLEAN_ROOT)
    result["dataset"] = relative_path.parts[0]

    try:
        with file_path.open(
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as handle:

            reader = csv.reader(handle)

            header = next(reader, None)

            if not header:
                raise ValueError("CSV is empty or has no header.")

            header = [column.strip() for column in header]

            duplicates = [
                column
                for column, count in Counter(header).items()
                if count > 1
            ]

            row_count = sum(1 for _ in reader)

            result["row_count"] = row_count
            result["column_count"] = len(header)
            result["columns"] = " | ".join(header)
            result["duplicate_columns"] = " | ".join(duplicates)

            if duplicates:
                result["status"] = "CHECK"
                result["error"] = "Duplicate column names found."

    except Exception as exc:
        result["status"] = "ERROR"
        result["error"] = str(exc)

    return result


def main() -> int:

    print("=" * 68)
    print(" ROLLOVERFORGE | CLEANED DATA INVENTORY")
    print("=" * 68)

    if not CLEAN_ROOT.exists():
        print(f"[ERROR] Clean folder not found: {CLEAN_ROOT}")
        return 1

    if not SELECTION_ROOT.exists():
        print(f"[ERROR] Selection folder not found: {SELECTION_ROOT}")
        return 1

    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    csv_files = sorted(CLEAN_ROOT.rglob("*.csv"))

    inventory = [
        inspect_csv(file_path)
        for file_path in csv_files
    ]

    actual_counts = Counter(
        item["dataset"]
        for item in inventory
    )

    print("\nDATASET FILE COUNTS")
    print("-" * 68)

    folder_checks_passed = True

    for dataset, expected_count in EXPECTED_COUNTS.items():

        actual_count = actual_counts.get(dataset, 0)
        passed = actual_count == expected_count

        status = "PASS" if passed else "CHECK"

        if not passed:
            folder_checks_passed = False

        print(
            f"[{status}] {dataset:<32} "
            f"Expected: {expected_count}  Found: {actual_count}"
        )

    unexpected_datasets = sorted(
        set(actual_counts) - set(EXPECTED_COUNTS)
    )

    if unexpected_datasets:
        folder_checks_passed = False
        print("\n[CHECK] Unexpected dataset folders:")
        for dataset in unexpected_datasets:
            print(f"       {dataset}")

    print("\nCSV FILE INVENTORY")
    print("-" * 68)

    for item in inventory:
        print(
            f"[{item['status']}] "
            f"{item['dataset']} | {item['file_name']} | "
            f"Rows: {item['row_count']} | "
            f"Columns: {item['column_count']}"
        )

        if item["error"]:
            print(f"       Detail: {item['error']}")

    if inventory:
        fieldnames = list(inventory[0].keys())

        with OUTPUT_FILE.open(
            "w",
            encoding="utf-8-sig",
            newline=""
        ) as handle:

            writer = csv.DictWriter(
                handle,
                fieldnames=fieldnames
            )
            writer.writeheader()
            writer.writerows(inventory)

    total_rows = sum(
        item["row_count"]
        for item in inventory
    )

    errors = sum(
        item["status"] == "ERROR"
        for item in inventory
    )

    checks = sum(
        item["status"] == "CHECK"
        for item in inventory
    )

    print("\nINVENTORY SUMMARY")
    print("-" * 68)
    print(f"CSV files found : {len(inventory)}")
    print(f"Total records   : {total_rows:,}")
    print(f"File errors     : {errors}")
    print(f"File warnings   : {checks}")
    print(f"Folder counts  : {'PASS' if folder_checks_passed else 'CHECK'}")

    if inventory:
        print(f"Manifest        : {OUTPUT_FILE}")

    print("=" * 68)

    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
