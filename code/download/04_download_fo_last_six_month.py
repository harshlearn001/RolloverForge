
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

            # Support both .zip and .zip.part
            filename = zip_path.name.lower()

            if filename.endswith(".zip.part"):
                base_name = zip_path.name[:-9]

            elif filename.endswith(".zip"):
                base_name = zip_path.name[:-4]

            else:
                raise ValueError(
                    f"Unexpected archive filename: {zip_path.name}"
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
# DOWNLOAD FO HISTORICAL ARCHIVE
# ============================================================

def download_fo(trade_date):

    date_str = trade_date.strftime("%d%m%Y")

    # Directly inside 01_DOWNLOAD
    output_dir = DOWNLOAD / "FO_last_six_month"

    output_dir.mkdir(parents=True, exist_ok=True)

    filename = f"fo{date_str}.zip"

    output_file = output_dir / filename

    temp_file = output_dir / f"{filename}.part"

    print("\n----------------------------------------")
    print(f"FO Trade Date : {trade_date}")
    print(f"Output        : {output_file.resolve()}")
    print("----------------------------------------")

    # --------------------------------------------------------
    # EXISTING ARCHIVE CHECK
    # --------------------------------------------------------

    if output_file.exists():

        main_csv = verify_zip(output_file)

        print("[SKIP] Valid FO archive already exists.")
        print(f"Size     : {output_file.stat().st_size:,} bytes")
        print(f"Main CSV : {main_csv}")

        return output_file

    # --------------------------------------------------------
    # REMOVE STALE TEMPORARY FILE
    # --------------------------------------------------------

    if temp_file.exists():

        print("[INFO] Removing previous incomplete temporary file.")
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
                "Temporary FO archive was not created."
            )

        if temp_file.stat().st_size == 0:
            raise ValueError(
                "Downloaded FO archive is empty."
            )

        # Verify before publishing
        main_csv = verify_zip(temp_file)

        # Rename only after successful validation
        temp_file.replace(output_file)

        print("\n[SUCCESS] FO archive downloaded.")
        print(f"File     : {output_file}")
        print(f"Size     : {output_file.stat().st_size:,} bytes")
        print(f"Main CSV : {main_csv}")

        return output_file

    except Exception as exc:

        print("\n[FAILED] FO download failed.")
        print(f"Reason: {exc}")

        if temp_file.exists():
            print(f"Temporary file preserved: {temp_file}")

        raise


# ============================================================
# ASK USER FOR TRADE DATE
# ============================================================

def ask_trade_date():

    while True:

        user_input = input(
            "\nEnter FO trade date (YYYY-MM-DD) or STOP: "
        ).strip()

        if user_input.upper() == "STOP":
            return None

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
# MANUAL SIX-MONTH DOWNLOAD SESSION
# ============================================================

def main():

    print("\n========================================")
    print(" ROLLOVERFORGE | FO LAST SIX MONTH")
    print("========================================")
    print("Enter one FO trading date at a time.")
    print("Type STOP when all dates are entered.")
    print("----------------------------------------")

    successful = 0
    skipped = 0
    failed = 0

    processed_dates = set()

    while True:

        trade_date = ask_trade_date()

        if trade_date is None:
            break

        # Avoid duplicate date entries in this session
        if trade_date in processed_dates:

            print(
                f"[SKIP] Date already entered in this session: "
                f"{trade_date}"
            )
            continue

        processed_dates.add(trade_date)

        try:

            output_file = download_fo(trade_date)

            if output_file.exists():
                # Count valid existing files as skipped
                # when they were already present before download.
                # Successful downloads are counted separately below.
                if output_file.stat().st_size > 0:
                    successful += 1

        except Exception:

            failed += 1

            print(
                "[INFO] You can enter another date "
                "or type STOP."
            )

    print("\n========================================")
    print(" FO SIX MONTH DOWNLOAD SUMMARY")
    print("========================================")
    print(f"Dates entered : {len(processed_dates)}")
    print(f"Successful    : {successful}")
    print(f"Failed        : {failed}")
    print(f"Output folder : {DOWNLOAD / 'FO_last_six_month'}")
    print("========================================")
    print("[INFO] Download session finished.")


# ============================================================
# EXECUTION
# ============================================================

if __name__ == "__main__":
    main()
