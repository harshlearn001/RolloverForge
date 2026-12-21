
from pathlib import Path
import sys
from datetime import datetime
from zipfile import ZipFile, BadZipFile


# ============================================================
# ROOT PROJECT
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# ============================================================
# PROJECT IMPORTS
# ============================================================

from config.paths import (
    ROOT,
    WORKSPACE,
    DATA_ROOT,
    DOWNLOAD,
    MONTH_SHEET,
)

from download.nse_client import NSEClient


# ============================================================
# NSE CM BHAVCOPY URL
# ============================================================

BASE_URL = (
    "https://nsearchives.nseindia.com/content/cm/"
    "BhavCopy_NSE_CM_0_0_0_{date}_F_0000.csv.zip"
)


# ============================================================
# ZIP VALIDATION
# ============================================================

def verify_zip(zip_path):

    try:

        with ZipFile(zip_path, "r") as archive:

            members = archive.namelist()

            if not members:
                raise ValueError("ZIP contains no files.")

            bad_member = archive.testzip()

            if bad_member:
                raise ValueError(
                    f"Corrupt ZIP member: {bad_member}"
                )

            csv_members = [
                name for name in members
                if name.lower().endswith(".csv")
            ]

            if len(csv_members) != 1:
                raise ValueError(
                    f"Expected one CSV, found {len(csv_members)}"
                )

            return csv_members

    except (BadZipFile, OSError) as exc:

        raise ValueError(
            f"Invalid ZIP archive: {zip_path}"
        ) from exc


# ============================================================
# DOWNLOAD CM LATEST MONTH STOCK
# ============================================================

def download_cm(expiry_date, trade_date):

    date_str = trade_date.strftime("%Y%m%d")

    output_dir = DOWNLOAD / "CM_latest_month_stock"

    output_dir.mkdir(parents=True, exist_ok=True)

    filename = (
        f"BhavCopy_NSE_CM_0_0_0_{date_str}_F_0000.csv.zip"
    )

    output_file = output_dir / filename

    # Temporary download file
    temp_file = output_dir / f"{filename}.part"

    print("\n========================================")
    print(" ROLLOVERFORGE | CM LATEST MONTH STOCK")
    print("========================================")

    print(f"Root Project : {ROOT}")
    print(f"Month        : {MONTH_SHEET}")
    print(f"Workspace    : {WORKSPACE}")
    print(f"Data Root    : {DATA_ROOT}")
    print(f"Trade Date   : {trade_date}")
    print(f"Expiry Date  : {expiry_date}")
    print(f"Destination  : {output_file.resolve()}")

    # --------------------------------------------------------
    # EXISTING FILE CHECK
    # --------------------------------------------------------

    if output_file.exists():

        try:

            members = verify_zip(output_file)

            print("\n[SKIP] Existing archive is valid.")
            print(
                f"Size: {output_file.stat().st_size:,} bytes"
            )
            print(f"CSV: {members[0]}")

            return output_file

        except ValueError as exc:

            # Preserve invalid existing file.
            raise RuntimeError(
                "Existing archive failed validation. "
                "It has been preserved for inspection. "
                f"Details: {exc}"
            ) from exc

    # --------------------------------------------------------
    # REMOVE ONLY STALE TEMPORARY FILE
    # --------------------------------------------------------

    if temp_file.exists():

        print("[INFO] Removing stale temporary download.")
        temp_file.unlink()

    # --------------------------------------------------------
    # DOWNLOAD
    # --------------------------------------------------------

    url = BASE_URL.format(date=date_str)

    print("\nDownloading:", url)

    try:

        result = NSEClient().fetch(
            url,
            temp_file
        )

        if not temp_file.exists():
            raise FileNotFoundError(
                "Temporary download file not found."
            )

        if temp_file.stat().st_size == 0:
            raise ValueError(
                "Downloaded archive is empty."
            )

        members = verify_zip(temp_file)

        # Atomic replacement after validation.
        temp_file.replace(output_file)

        print("\n[SUCCESS] CM download completed.")
        print(f"Source Result : {result}")
        print(f"Final File    : {output_file.resolve()}")
        print(
            f"Size          : {output_file.stat().st_size:,} bytes"
        )
        print(f"CSV Member    : {members[0]}")

        return output_file

    except Exception as exc:

        print("\n[FAILED] CM download failed.")
        print(f"Reason: {exc}")

        # Preserve any temporary file for diagnosis.
        print(f"Temporary file: {temp_file}")

        raise


# ============================================================
# ASK USER FOR DATE
# ============================================================

def ask_trade_date():

    while True:

        user_input = input(
            "\nEnter CM trade date (YYYY-MM-DD): "
        ).strip()

        try:

            return datetime.strptime(
                user_input,
                "%Y-%m-%d"
            ).date()

        except ValueError:

            print(
                "[ERROR] Invalid date. "
                "Use YYYY-MM-DD."
            )


# ============================================================
# STANDALONE EXECUTION
# ============================================================

if __name__ == "__main__":

    print("\n========================================")
    print(" ROLLOVERFORGE | CM DOWNLOADER")
    print("========================================")

    trade_date = ask_trade_date()

    result = download_cm(
        expiry_date=trade_date,
        trade_date=trade_date,
    )

    print("\n========================================")
    print(" CM DOWNLOAD TEST FINISHED")
    print("========================================")

    print(f"Result: {result}")
