
from pathlib import Path

# ============================================================
# ROOT PROJECT
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

# ============================================================
# MONTHLY PROJECT SELECTION
# ============================================================

MONTH_SHEET = "November_sheet_data"

VALID_MONTH_SHEETS = (
    "November_sheet_data",
    "December_sheet_data",
    "January_sheet_data",
)

if MONTH_SHEET not in VALID_MONTH_SHEETS:
    raise ValueError(
        f"Invalid MONTH_SHEET: {MONTH_SHEET}"
    )

# ============================================================
# MONTHLY WORKSPACE
# ============================================================

WORKSPACE = ROOT / "data" / MONTH_SHEET

# ============================================================
# MONTHLY DATA DIRECTORIES
# ============================================================

DATA_ROOT = WORKSPACE

DOWNLOAD = DATA_ROOT / "01_DOWNLOAD"
EXTRACT = DATA_ROOT / "02_EXTRACT"
CLEAN = DATA_ROOT / "03_CLEAN"
OUTPUT = DATA_ROOT / "04_REPORT"
MASTER = DATA_ROOT / "04_MASTER"

# ============================================================
# MONTHLY LOGS
# ============================================================

LOGS = WORKSPACE / "logs"


# ============================================================
# DIRECTORY CREATION
# ============================================================

def ensure_dirs():

    for path in (
        DOWNLOAD,
        EXTRACT,
        CLEAN,
        OUTPUT,
        LOGS,
    ):
        path.mkdir(parents=True, exist_ok=True)


# ============================================================
# MONTH PATH HELPER
# ============================================================

def month_path(base, month):
    return base / month
