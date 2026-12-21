
from pathlib import Path
import sys
from datetime import datetime
from zipfile import ZipFile, BadZipFile

# ============================================================
# PROJECT ROOT
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# ============================================================
# PROJECT IMPORTS
# ============================================================

from config.paths import DOWNLOAD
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
                raise ValueError("ZIP archive is empty.")

            bad_member = archive.testzip()

            if bad_member:
                raise BadZipFile(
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
            f"Invalid CM ZIP: {zip_path}"
        ) from exc


# ============================================================
# DOWNLOAD CM PREVIOUS MONTH STOCK
# ============================================================

def download_cm_previous(expiry_date, trade_date):

    date_str = trade_date.strftime("%Y%m%d")

    # Directly inside 01_DOWNLOAD.
    # No YYYY-MM subfolder.

    output_dir = DOWNLOAD / "CM_previous_month_stock"

    output_dir.mkdir(parents=True, exist_ok=True)

    filename = (
        f"BhavCopy_NSE_CM_0_0_0_{date_str}_F_0000.csv.zip"
    )

    output_file = output_dir / filename

    temp_file = output_dir / f"{filename}.part"

    print("\n========================================")
    print(" ROLLOVERFORGE | CM PREVIOUS MONTH STOCK")
    print("========================================")
    print(f"Trade Date : {trade_date}")
    print(f"Expiry Date: {expiry_date}")
    print(f"Output     : {output_file.resolve()}")
    print("----------------------------------------")

    # --------------------------------------------------------
    # EXISTING FILE CHECK
    # --------------------------------------------------------

    if output_file.exists():

        members = verify_zip(output_file)

        print("\n[SKIP] Valid archive already exists.")
        print(f"Size: {output_file.stat().st_size:,} bytes")
        print(f"CSV: {members[0]}")

        return output_file

    # --------------------------------------------------------
    # REMOVE STALE TEMPORARY FILE
    # --------------------------------------------------------

    if temp_file.exists():
        temp_file.unlink()

    # --------------------------------------------------------
    # DOWNLOAD
    # --------------------------------------------------------

    url = BASE_URL.format(date=date_str)

    print(f"Downloading: {url}")

    try:

        result = NSEClient().fetch(
            url,
            temp_file
        )

        if not temp_file.exists() or temp_file.stat().st_size == 0:
            raise ValueError(
                "Downloaded archive is missing or empty."
            )

        members = verify_zip(temp_file)

        # Finalize only after successful validation.
        temp_file.replace(output_file)

        print("\n[SUCCESS] CM previous month download completed")
        print(f"File: {output_file.resolve()}")
        print(f"Size: {output_file.stat().st_size:,} bytes")
        print(f"CSV: {members[0]}")

        return output_file

    except Exception as exc:

        print("\n[FAILED] CM previous month download failed")
        print(f"Reason: {exc}")
        print(f"Temporary file, if present: {temp_file}")

        raise


# ============================================================
# STANDALONE EXECUTION
# ============================================================

if __name__ == "__main__":

    while True:

        user_date = input(
            "\nEnter CM previous-month trade date (YYYY-MM-DD): "
        ).strip()

        try:

            trade_date = datetime.strptime(
                user_date,
                "%Y-%m-%d"
            ).date()

            break

        except ValueError:

            print(
                "[ERROR] Invalid date. "
                "Example: 2026-10-27"
            )

    # Standalone test.
    expiry_date = trade_date

    download_cm_previous(
        expiry_date=expiry_date,
        trade_date=trade_date
    )
