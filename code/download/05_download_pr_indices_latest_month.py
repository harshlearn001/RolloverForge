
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
# NSE PR BHAVCOPY URL
# ============================================================

BASE_URL = (
    "https://nsearchives.nseindia.com/"
    "archives/equities/bhavcopy/pr/PR{date}.zip"
)


# ============================================================
# VERIFY PR ZIP ARCHIVE
# ============================================================


def verify_zip(zip_path):

    try:

        with ZipFile(zip_path, "r") as archive:

            members = archive.namelist()

            if not members:
                raise ValueError("PR ZIP archive is empty.")

            bad_member = archive.testzip()

            if bad_member:
                raise BadZipFile(
                    f"Corrupt ZIP member: {bad_member}"
                )

            # ZIP filename:
            # PR231126.zip
            # PR231126.zip.part

            filename = zip_path.name.lower()

            if filename.endswith(".zip.part"):
                base_name = zip_path.name[:-9]

            elif filename.endswith(".zip"):
                base_name = zip_path.name[:-4]

            else:
                raise ValueError(
                    f"Unexpected PR archive filename: {zip_path.name}"
                )

            # Convert DDMMYY to DDMMYYYY
            date_part = base_name[2:]

            trade_date = datetime.strptime(
                date_part,
                "%d%m%y"
            )

            expected_csv = (
                f"pr{trade_date.strftime('%d%m%Y')}.csv"
            ).lower()

            matching_csv = [
                name for name in members
                if Path(name).name.lower() == expected_csv
            ]

            if len(matching_csv) != 1:
                raise ValueError(
                    f"Expected main PR CSV: {expected_csv}. "
                    f"Found: {matching_csv}. "
                    f"Archive members: {members}"
                )

            return matching_csv[0]

    except (BadZipFile, OSError) as exc:

        raise ValueError(
            f"Invalid PR ZIP archive: {zip_path}"
        ) from exc

# ============================================================
# DOWNLOAD PR LATEST MONTH
# ============================================================

def download_pr(expiry_date, trade_date):

    date_str = trade_date.strftime("%d%m%y")

    # Directly inside 01_DOWNLOAD.
    # No YYYY-MM subfolder.

    output_dir = DOWNLOAD / "PR_latest_month_indices"

    output_dir.mkdir(parents=True, exist_ok=True)

    filename = f"PR{date_str}.zip"

    output_file = output_dir / filename

    temp_file = output_dir / f"{filename}.part"

    print("\n========================================")
    print(" ROLLOVERFORGE | PR LATEST MONTH")
    print("========================================")
    print(f"Trade Date : {trade_date}")
    print(f"Expiry Date: {expiry_date}")
    print(f"Output     : {output_file.resolve()}")
    print("----------------------------------------")

    # --------------------------------------------------------
    # EXISTING FILE CHECK
    # --------------------------------------------------------

    if output_file.exists():

        main_csv = verify_zip(output_file)

        print("\n[SKIP] Valid PR archive already exists.")
        print(f"Size     : {output_file.stat().st_size:,} bytes")
        print(f"Main CSV : {main_csv}")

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

        NSEClient().fetch(
            url,
            temp_file
        )

        if not temp_file.exists():
            raise FileNotFoundError(
                "Temporary PR archive was not created."
            )

        if temp_file.stat().st_size == 0:
            raise ValueError(
                "Downloaded PR archive is empty."
            )

        main_csv = verify_zip(temp_file)

        # Publish final ZIP only after validation.
        temp_file.replace(output_file)

        print("\n[SUCCESS] PR download completed")
        print(f"File     : {output_file.resolve()}")
        print(f"Size     : {output_file.stat().st_size:,} bytes")
        print(f"Main CSV : {main_csv}")

        return output_file

    except Exception as exc:

        print("\n[FAILED] PR download failed")
        print(f"Reason: {exc}")
        print(f"Temporary file, if present: {temp_file}")

        raise


# ============================================================
# ASK USER FOR TRADE DATE
# ============================================================

def ask_trade_date():

    while True:

        user_input = input(
            "\nEnter PR trade date (YYYY-MM-DD): "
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
    print(" ROLLOVERFORGE | PR DOWNLOADER")
    print("========================================")

    trade_date = ask_trade_date()

    # Standalone test.
    expiry_date = trade_date

    result = download_pr(
        expiry_date=expiry_date,
        trade_date=trade_date
    )

    print("\n========================================")
    print(" PR DOWNLOAD TEST FINISHED")
    print("========================================")
    print(f"Result: {result}")
