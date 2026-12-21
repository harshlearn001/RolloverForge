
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
# NSE FO MARKET ACTIVITY URL
# ============================================================

BASE_URL = (
    "https://nsearchives.nseindia.com/"
    "archives/fo/mkt/fo{date}.zip"
)


# ============================================================
# VERIFY FO ZIP ARCHIVE
# ============================================================



def verify_zip(zip_path):

    try:

        with ZipFile(zip_path, "r") as archive:

            members = archive.namelist()

            if not members:
                raise ValueError("FO ZIP archive is empty.")

            # Verify ZIP integrity
            bad_member = archive.testzip()

            if bad_member:
                raise BadZipFile(
                    f"Corrupt ZIP member: {bad_member}"
                )

            # Handle both:
            # fo23112026.zip
            # fo23112026.zip.part

            zip_name = zip_path.name

            if zip_name.lower().endswith(".zip.part"):
                base_name = zip_name[:-9]

            elif zip_name.lower().endswith(".zip"):
                base_name = zip_name[:-4]

            else:
                raise ValueError(
                    f"Unexpected FO archive filename: {zip_name}"
                )

            expected_csv = f"{base_name}.csv".lower()

            matching_csv = [
                name for name in members
                if Path(name).name.lower() == expected_csv
            ]

            if len(matching_csv) != 1:
                raise ValueError(
                    f"Expected main FO CSV: {expected_csv}. "
                    f"Found: {matching_csv}"
                )

            return matching_csv[0]

    except (BadZipFile, OSError) as exc:

        raise ValueError(
            f"Invalid FO ZIP archive: {zip_path}"
        ) from exc

# ============================================================
# DOWNLOAD FO LATEST MONTH
# ============================================================

def download_fo(expiry_date, trade_date):

    date_str = trade_date.strftime("%d%m%Y")

    # Directly inside 01_DOWNLOAD.
    # No YYYY-MM subfolder.

    output_dir = DOWNLOAD / "FO_latest_month"

    output_dir.mkdir(parents=True, exist_ok=True)

    filename = f"fo{date_str}.zip"

    output_file = output_dir / filename

    temp_file = output_dir / f"{filename}.part"

    print("\n========================================")
    print(" ROLLOVERFORGE | FO LATEST MONTH")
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

        print("\n[SKIP] Valid FO archive already exists.")
        print(f"Size: {output_file.stat().st_size:,} bytes")
        print(f"Main CSV: {members[0]}")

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

        if not temp_file.exists():
            raise FileNotFoundError(
                "Temporary FO archive was not created."
            )

        if temp_file.stat().st_size == 0:
            raise ValueError(
                "Downloaded FO archive is empty."
            )

        members = verify_zip(temp_file)

        # Publish final ZIP only after validation.
        temp_file.replace(output_file)

        print("\n[SUCCESS] FO download completed")
        print(f"File      : {output_file.resolve()}")
        print(f"Size      : {output_file.stat().st_size:,} bytes")
        print(f"Main CSV  : {members[0]}")

        return output_file

    except Exception as exc:

        print("\n[FAILED] FO download failed")
        print(f"Reason: {exc}")
        print(f"Temporary file, if present: {temp_file}")

        raise


# ============================================================
# ASK USER FOR TRADE DATE
# ============================================================

def ask_trade_date():

    while True:

        user_input = input(
            "\nEnter FO trade date (YYYY-MM-DD): "
        ).strip()

        try:

            return datetime.strptime(
                user_input,
                "%Y-%m-%d"
            ).date()

        except ValueError:

            print(
                "[ERROR] Invalid date. "
                "Example: 2026-11-23"
            )


# ============================================================
# STANDALONE EXECUTION
# ============================================================

if __name__ == "__main__":

    print("\n========================================")
    print(" ROLLOVERFORGE | FO DOWNLOADER")
    print("========================================")

    trade_date = ask_trade_date()

    # Standalone test.
    expiry_date = trade_date

    result = download_fo(
        expiry_date=expiry_date,
        trade_date=trade_date
    )

    print("\n========================================")
    print(" FO DOWNLOAD TEST FINISHED")
    print("========================================")
    print(f"Result: {result}")
