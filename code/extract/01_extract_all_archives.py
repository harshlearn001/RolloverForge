
from pathlib import Path
import sys
from zipfile import ZipFile, BadZipFile
from pathlib import PurePosixPath, PureWindowsPath


# ============================================================
# PROJECT ROOT
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# ============================================================
# PROJECT IMPORTS
# ============================================================

from config.paths import DOWNLOAD, EXTRACT


# ============================================================
# EXTRACTION CATEGORIES
# ============================================================

CATEGORIES = (

    "CM_latest_month_stock",

    "CM_previous_month_stock",

    "FO_latest_month",

    "FO_last_six_month",

    "PR_latest_month_indices",

    "PR_previous_month_indices",

)


# ============================================================
# VERIFY ZIP ARCHIVE
# ============================================================

def verify_zip(zip_path):

    with ZipFile(zip_path, "r") as archive:

        members = archive.namelist()

        if not members:
            raise ValueError("ZIP archive is empty.")

        bad_member = archive.testzip()

        if bad_member:
            raise BadZipFile(
                f"Corrupt ZIP member: {bad_member}"
            )

        return members


# ============================================================
# CHECK ZIP PATH SAFETY
# ============================================================

def validate_members(members):

    for member in members:

        # ZIP paths conventionally use forward slashes.
        normalized = member.replace("\\", "/")

        posix_path = PurePosixPath(normalized)
        windows_path = PureWindowsPath(member)

        if (
            posix_path.is_absolute()
            or windows_path.is_absolute()
            or windows_path.drive
            or ".." in posix_path.parts
        ):

            raise ValueError(
                f"Unsafe ZIP member path: {member}"
            )


# ============================================================
# EXTRACT ONE ZIP ARCHIVE
# ============================================================

def extract_archive(zip_path, category_output):

    archive_name = zip_path.stem

    final_dir = category_output / archive_name

    temp_dir = category_output / f".{archive_name}.extracting"

    print("\n----------------------------------------")
    print(f"Archive : {zip_path.name}")
    print(f"Category: {category_output.name}")
    print("----------------------------------------")

    # --------------------------------------------------------
    # EXISTING EXTRACTION CHECK
    # --------------------------------------------------------

    if final_dir.exists():

        print("[SKIP] Extraction folder already exists.")
        print(f"Folder: {final_dir}")

        return "SKIPPED"

    # --------------------------------------------------------
    # INCOMPLETE EXTRACTION CHECK
    # --------------------------------------------------------

    if temp_dir.exists():

        raise FileExistsError(
            "Previous incomplete extraction folder exists. "
            f"Inspect manually before continuing: {temp_dir}"
        )

    # --------------------------------------------------------
    # VERIFY ARCHIVE
    # --------------------------------------------------------

    members = verify_zip(zip_path)

    validate_members(members)

    # --------------------------------------------------------
    # EXTRACT TO TEMPORARY FOLDER
    # --------------------------------------------------------

    temp_dir.mkdir(parents=True)

    try:

        with ZipFile(zip_path, "r") as archive:

            archive.extractall(temp_dir)

        # ----------------------------------------------------
        # VERIFY EXTRACTED FILE COUNT
        # ----------------------------------------------------

        expected_files = sum(
            1 for name in members
            if not name.endswith("/")
        )

        actual_files = sum(
            1 for path in temp_dir.rglob("*")
            if path.is_file()
        )

        if actual_files != expected_files:

            raise ValueError(
                "Extracted file count mismatch. "
                f"Expected: {expected_files}, "
                f"Found: {actual_files}"
            )

        # ----------------------------------------------------
        # PUBLISH COMPLETED EXTRACTION
        # ----------------------------------------------------

        temp_dir.replace(final_dir)

        print("[SUCCESS] Extraction completed.")
        print(f"Files  : {actual_files}")
        print(f"Folder : {final_dir}")

        return "SUCCESS"

    except Exception:

        print("[FAILED] Extraction failed.")
        print(f"Incomplete folder preserved: {temp_dir}")

        raise


# ============================================================
# EXTRACT ALL CATEGORIES
# ============================================================

def main():

    print("\n========================================")
    print(" ROLLOVERFORGE | ZIP EXTRACTION ENGINE")
    print("========================================")

    print(f"Download root : {DOWNLOAD}")
    print(f"Extract root  : {EXTRACT}")

    # --------------------------------------------------------
    # CREATE EXTRACTION ROOT
    # --------------------------------------------------------

    EXTRACT.mkdir(parents=True, exist_ok=True)

    total_success = 0
    total_skipped = 0
    total_failed = 0
    total_archives = 0

    # --------------------------------------------------------
    # PROCESS EACH CATEGORY
    # --------------------------------------------------------

    for category in CATEGORIES:

        source_dir = DOWNLOAD / category

        output_dir = EXTRACT / category

        print("\n========================================")
        print(f" CATEGORY: {category}")
        print("========================================")

        if not source_dir.exists():

            print("[WARNING] Download category not found.")
            print(source_dir)

            continue

        output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        zip_files = sorted(
            source_dir.glob("*.zip")
        )

        if not zip_files:

            print("[INFO] No ZIP archives found.")
            continue

        print(f"ZIP archives found: {len(zip_files)}")

        for zip_path in zip_files:

            total_archives += 1

            try:

                status = extract_archive(
                    zip_path,
                    output_dir
                )

                if status == "SUCCESS":
                    total_success += 1

                elif status == "SKIPPED":
                    total_skipped += 1

            except Exception as exc:

                total_failed += 1

                print(f"[ERROR] {exc}")

    # --------------------------------------------------------
    # FINAL SUMMARY
    # --------------------------------------------------------

    print("\n========================================")
    print(" ROLLOVERFORGE | EXTRACTION SUMMARY")
    print("========================================")

    print(f"Total archives : {total_archives}")
    print(f"Successful     : {total_success}")
    print(f"Skipped        : {total_skipped}")
    print(f"Failed         : {total_failed}")

    print(f"\nExtract folder: {EXTRACT}")

    print("\n========================================")

    if total_failed:
        print("[WARNING] Some archives require attention.")
    else:
        print("[SUCCESS] Extraction stage completed.")

    print("========================================")


# ============================================================
# EXECUTION
# ============================================================

if __name__ == "__main__":

    main()
