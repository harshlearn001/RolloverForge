
from pathlib import Path
import sys
import csv


# ============================================================
# PROJECT ROOT
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# ============================================================
# PROJECT IMPORTS
# ============================================================

from config.paths import EXTRACT



CATEGORIES = [
    "CM_latest_month_stock",
    "CM_previous_month_stock",
    "FO_latest_month",
    "FO_last_six_month",
    "PR_latest_month_indices",
    "PR_previous_month_indices",
]


def inspect_csv(path):

    print("\n" + "-" * 70)
    print("FILE:", path.name)
    print("-" * 70)

    try:
        with path.open(
            "r",
            encoding="utf-8-sig",
            newline=""
        ) as file:

            reader = csv.reader(file)

            header = next(reader, None)
            sample = next(reader, None)

            if header is None:
                print("[WARNING] Empty CSV")
                return

            print("COLUMN COUNT:", len(header))

            print("\nHEADERS:")
            for index, column in enumerate(header, start=1):
                print(f"{index:02d}. {column.strip()}")

            print("\nFIRST DATA ROW:")
            print(sample)

    except Exception as exc:
        print("[ERROR]", exc)


def main():

    print("\nROLLOVERFORGE | SOURCE SCHEMA INSPECTION")

    for category in CATEGORIES:

        folder = EXTRACT / category

        print("\n" + "=" * 70)
        print("CATEGORY:", category)
        print("=" * 70)

        if not folder.exists():
            print("[MISSING]", folder)
            continue

        csv_files = sorted(folder.rglob("*.csv"))

        print("CSV FILES FOUND:", len(csv_files))

        for csv_path in csv_files:
            inspect_csv(csv_path)


if __name__ == "__main__":
    main()
