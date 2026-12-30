
from __future__ import annotations

import re
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd


# ============================================================
# ROLLOVERFORGE | SPOT FEATURES + CORPORATE ACTION ADJUSTMENT
# ============================================================
#
# Features:
#   SPOT
#   PREVIOUS_SPOT                  Raw previous closing price
#   ADJUSTED_PREVIOUS_SPOT         Corporate-action-adjusted price
#   M_O_M_PCT
#
# Identity:
#   ISIN is primary.
#   Symbol is secondary.
#
# Universe:
#   Actual current FUTSTK symbols.
#
# Corporate actions:
#   Verified master only.
#   Effective date must fall inside comparison period.
#   Raw source prices are never modified.
#
# Safety:
#   Source CSVs are read-only.
#   Existing output is never overwritten.
# ============================================================


# ------------------------------------------------------------
# PROJECT PATHS
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = PROJECT_ROOT / "data" / "November_sheet_data"

CLEAN = DATA_ROOT / "03_CLEAN"

CM_CURRENT_DIR = CLEAN / "CM_latest_month_stock"
CM_PREVIOUS_DIR = CLEAN / "CM_previous_month_stock"
FO_CURRENT_DIR = CLEAN / "FO_latest_month"

REFERENCE_DIR = PROJECT_ROOT / "data" / "reference"

CORPORATE_ACTION_FILE = (
    REFERENCE_DIR / "corporate_actions_master.csv"
)

OUTPUT_DIR = DATA_ROOT / "05_ROLLOVER_FEATURES"

# Separate test output: never overwrite original production output.
OUTPUT_SUFFIX = "_CA_TEST"


# ------------------------------------------------------------
# NORMALIZATION
# ------------------------------------------------------------

def normalize(series: pd.Series) -> pd.Series:

    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace(
            {
                "": pd.NA,
                "NAN": pd.NA,
                "NONE": pd.NA,
            }
        )
    )


# ------------------------------------------------------------
# DATE-DRIVEN FILE DISCOVERY
# ------------------------------------------------------------

def discover_dated_file(
    folder: Path,
    pattern: str,
    target_month: tuple[int, int] | None = None,
) -> tuple[Path, date]:

    if not folder.is_dir():
        raise FileNotFoundError(
            f"Missing source folder: {folder}"
        )

    matches = []

    for path in folder.glob(pattern):

        if not path.is_file():
            continue

        match = re.search(
            r"(\d{8})\.csv$",
            path.name,
            re.IGNORECASE,
        )

        if not match:
            continue

        try:
            file_date = datetime.strptime(
                match.group(1),
                "%Y%m%d",
            ).date()

        except ValueError as exc:
            raise ValueError(
                f"Invalid date in filename: {path.name}"
            ) from exc

        if target_month is not None:

            if (
                file_date.year,
                file_date.month,
            ) != target_month:
                continue

        matches.append((file_date, path))

    if not matches:
        raise FileNotFoundError(
            f"No matching CSV found.\n"
            f"Folder: {folder}\n"
            f"Pattern: {pattern}\n"
            f"Target month: {target_month}"
        )

    latest_date = max(
        item[0] for item in matches
    )

    latest_files = [
        path
        for file_date, path in matches
        if file_date == latest_date
    ]

    if len(latest_files) != 1:
        raise RuntimeError(
            f"Ambiguous files for {latest_date}:\n"
            + "\n".join(str(p) for p in latest_files)
        )

    return latest_files[0], latest_date


def get_previous_calendar_month(
    current_date: date,
) -> tuple[int, int]:

    if current_date.month == 1:
        return current_date.year - 1, 12

    return current_date.year, current_date.month - 1


def resolve_input_files():

    current_file, current_date = discover_dated_file(
        CM_CURRENT_DIR,
        "cm_equity_latest_????????.csv",
    )

    previous_month = get_previous_calendar_month(
        current_date
    )

    previous_file, previous_date = discover_dated_file(
        CM_PREVIOUS_DIR,
        "cm_equity_previous_????????.csv",
        target_month=previous_month,
    )

    futures_file = (
        FO_CURRENT_DIR
        / f"fo_futures_latest_{current_date.strftime('%Y%m%d')}.csv"
    )

    if not futures_file.is_file():
        raise FileNotFoundError(
            f"Matching current-date FO file not found:\n"
            f"{futures_file}"
        )

    output_file = (
        OUTPUT_DIR
        / (
            f"spot_M_o_M_"
            f"{current_date.strftime('%Y%m%d')}"
            f"{OUTPUT_SUFFIX}.csv"
        )
    )

    print("\nDATE-DRIVEN INPUT DISCOVERY")
    print("-" * 72)

    print(f"Current CM date  : {current_date}")
    print(f"Previous CM date : {previous_date}")
    print(f"Target month     : {previous_month}")

    print(f"\nCurrent CM       : {current_file}")
    print(f"Previous CM      : {previous_file}")
    print(f"Current FO       : {futures_file}")
    print(f"Corporate master : {CORPORATE_ACTION_FILE}")
    print(f"Output           : {output_file}")

    return (
        current_file,
        previous_file,
        futures_file,
        output_file,
    )


# ------------------------------------------------------------
# LOAD CORPORATE ACTION MASTER
# ------------------------------------------------------------

def load_corporate_action_master() -> pd.DataFrame:

    if not CORPORATE_ACTION_FILE.is_file():
        raise FileNotFoundError(
            f"Corporate Action Master missing:\n"
            f"{CORPORATE_ACTION_FILE}"
        )

    df = pd.read_csv(
        CORPORATE_ACTION_FILE,
        encoding="utf-8-sig",
        dtype="string",
        low_memory=False,
    )

    required = {
        "SYMBOL",
        "COMPANY_NAME",
        "ACTION_TYPE",
        "OLD_ISIN",
        "NEW_ISIN",
        "EX_DATE",
        "ADJUSTMENT_FACTOR",
        "SOURCE_EXCHANGE",
        "SOURCE_CIRCULAR",
        "VERIFICATION_STATUS",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            "Corporate Action Master missing columns: "
            f"{sorted(missing)}"
        )

    df["SYMBOL_KEY"] = normalize(df["SYMBOL"])
    df["OLD_ISIN_KEY"] = normalize(df["OLD_ISIN"])
    df["NEW_ISIN_KEY"] = normalize(df["NEW_ISIN"])
    df["VERIFICATION_KEY"] = normalize(
        df["VERIFICATION_STATUS"]
    )

    df["EX_DATE_KEY"] = pd.to_datetime(
        df["EX_DATE"],
        errors="coerce",
    ).dt.date

    df["FACTOR_KEY"] = pd.to_numeric(
        df["ADJUSTMENT_FACTOR"],
        errors="coerce",
    )

    if df.empty:
        raise ValueError(
            "Corporate Action Master is empty."
        )

    required_identity = [
        "SYMBOL_KEY",
        "OLD_ISIN_KEY",
        "NEW_ISIN_KEY",
        "EX_DATE_KEY",
        "VERIFICATION_KEY",
    ]

    if df[required_identity].isna().any().any():
        raise ValueError(
            "Corporate Action Master contains blank or invalid "
            "identity/date fields."
        )

    verified = df["VERIFICATION_KEY"].eq("VERIFIED")

    if (
        df.loc[verified, "FACTOR_KEY"].isna().any()
        or df.loc[verified, "FACTOR_KEY"].le(0).any()
    ):
        raise ValueError(
            "Verified corporate actions must have a "
            "positive numeric adjustment factor."
        )

    duplicate_key = [
        "SYMBOL_KEY",
        "OLD_ISIN_KEY",
        "NEW_ISIN_KEY",
        "EX_DATE_KEY",
    ]

    if df.duplicated(duplicate_key).any():
        raise ValueError(
            "Duplicate corporate-action event keys found."
        )

    print("\nCORPORATE ACTION MASTER")
    print("-" * 72)
    print(f"Events loaded       : {len(df)}")
    print(f"Verified events     : {int(verified.sum())}")
    print(f"Other status events : {int((~verified).sum())}")

    return df


# ------------------------------------------------------------
# FIND MATCHING CORPORATE ACTION
# ------------------------------------------------------------

def find_corporate_action(
    master: pd.DataFrame,
    symbol: str,
    old_isin: str,
    new_isin: str,
    previous_date: pd.Timestamp,
    current_date: pd.Timestamp,
) -> dict:

    """
    Find verified actions for an exact symbol and ISIN transition.

    The event ex-date must satisfy:

        previous_date < EX_DATE <= current_date

    Multiple verified events in the interval have their
    adjustment factors multiplied.
    """

    previous_day = previous_date.date()
    current_day = current_date.date()

    matches = master.loc[
        master["SYMBOL_KEY"].eq(symbol)
        & master["OLD_ISIN_KEY"].eq(old_isin)
        & master["NEW_ISIN_KEY"].eq(new_isin)
        & master["EX_DATE_KEY"].gt(previous_day)
        & master["EX_DATE_KEY"].le(current_day)
    ].copy()

    if matches.empty:

        return {
            "found": False,
            "verified": False,
            "factor": None,
            "action_type": None,
            "status": "NO_VERIFIED_ACTION",
        }

    if not matches["VERIFICATION_KEY"].eq("VERIFIED").all():

        return {
            "found": True,
            "verified": False,
            "factor": None,
            "action_type": None,
            "status": "UNVERIFIED_ACTION",
        }

    if (
        matches["FACTOR_KEY"].isna().any()
        or matches["FACTOR_KEY"].le(0).any()
    ):
        raise ValueError(
            f"Invalid adjustment factor for {symbol}."
        )

    combined_factor = float(
        matches["FACTOR_KEY"].prod()
    )

    action_types = sorted(
        matches["ACTION_TYPE"]
        .dropna()
        .astype(str)
        .unique()
        .tolist()
    )

    return {
        "found": True,
        "verified": True,
        "factor": combined_factor,
        "action_type": ";".join(action_types),
        "status": "VERIFIED_ADJUSTMENT_APPLIED",
    }


# ------------------------------------------------------------
# LOAD CASH MARKET FILE
# ------------------------------------------------------------

def load_cash_file(
    path: Path,
) -> tuple[pd.DataFrame, pd.Timestamp]:

    if not path.is_file():
        raise FileNotFoundError(path)

    df = pd.read_csv(
        path,
        low_memory=False,
        dtype={
            "TckrSymb": "string",
            "SctySrs": "string",
            "ISIN": "string",
        },
    )

    required = {
        "TradDt",
        "TckrSymb",
        "SctySrs",
        "ISIN",
        "ClsPric",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"{path.name}: missing columns {sorted(missing)}"
        )

    df["SYMBOL_KEY"] = normalize(df["TckrSymb"])
    df["SERIES_KEY"] = normalize(df["SctySrs"])
    df["ISIN_KEY"] = normalize(df["ISIN"])

    df["SPOT_PRICE"] = pd.to_numeric(
        df["ClsPric"],
        errors="coerce",
    )

    dates = (
        pd.to_datetime(
            df["TradDt"],
            errors="coerce",
        )
        .dropna()
        .dt.normalize()
        .unique()
    )

    if len(dates) != 1:
        raise ValueError(
            f"{path.name}: expected one trade date; "
            f"found {len(dates)}"
        )

    df = df.loc[
        df["SERIES_KEY"].eq("EQ")
    ].copy()

    if df.empty:
        raise ValueError(
            f"{path.name}: no EQ records found."
        )

    if df["SYMBOL_KEY"].isna().any():
        raise ValueError(
            f"{path.name}: blank EQ symbols found."
        )

    return df, pd.Timestamp(dates[0])


# ------------------------------------------------------------
# LOAD CURRENT FUTURES SYMBOL UNIVERSE
# ------------------------------------------------------------

def load_current_futures_symbols(
    path: Path,
) -> tuple[list[str], pd.Timestamp]:

    if not path.is_file():
        raise FileNotFoundError(path)

    df = pd.read_csv(
        path,
        usecols=["INSTRUMENT", "SYMBOL"],
        dtype="string",
    )

    instruments = normalize(df["INSTRUMENT"])
    symbols = normalize(df["SYMBOL"])

    trade_date_match = re.search(
        r"(20\d{6})",
        path.name,
    )

    if not trade_date_match:
        raise ValueError(
            "Cannot extract futures trade date from filename."
        )

    trade_date = pd.to_datetime(
        trade_date_match.group(1),
        format="%Y%m%d",
    )

    futstk = symbols.loc[
        instruments.eq("FUTSTK")
    ].dropna()

    unique_symbols = sorted(
        futstk.unique().tolist()
    )

    if not unique_symbols:
        raise ValueError(
            "No FUTSTK symbols found in current FO file."
        )

    return unique_symbols, trade_date


# ------------------------------------------------------------
# BUILD OUTPUT RECORD
# ------------------------------------------------------------

def new_record(
    symbol: str,
    current_date: pd.Timestamp,
    previous_date: pd.Timestamp,
) -> dict:

    return {
        "TRADE_DATE": current_date.strftime("%Y-%m-%d"),
        "PREVIOUS_TRADE_DATE": previous_date.strftime("%Y-%m-%d"),
        "SYMBOL": symbol,
        "ISIN": None,
        "SPOT": None,
        "PREVIOUS_SYMBOL": None,
        "PREVIOUS_ISIN": None,

        # Raw previous source price is preserved.
        "PREVIOUS_SPOT": None,

        # Corporate-action-adjusted comparison price.
        "ADJUSTED_PREVIOUS_SPOT": None,

        "CORPORATE_ACTION_FACTOR": None,
        "CORPORATE_ACTION_TYPE": None,
        "CORPORATE_ACTION_STATUS": "NOT_EVALUATED",

        "M_O_M_PCT": None,
        "IDENTITY_STATUS": None,
        "CALC_STATUS": None,
    }


# ------------------------------------------------------------
# APPLY VERIFIED CORPORATE ACTION
# ------------------------------------------------------------

def apply_corporate_action(
    record: dict,
    action: dict,
    previous_spot,
) -> bool:

    """
    Apply verified factor to raw previous closing price.

    Returns True only when a valid adjusted price is produced.
    """

    if not action["found"] or not action["verified"]:

        record["CORPORATE_ACTION_STATUS"] = action["status"]

        record["CALC_STATUS"] = "IDENTITY_MISMATCH"

        return False

    factor = action["factor"]

    if pd.isna(previous_spot) or previous_spot <= 0:

        record["CORPORATE_ACTION_STATUS"] = (
            "VERIFIED_ACTION_INVALID_PREVIOUS_SPOT"
        )

        record["CALC_STATUS"] = "INVALID_PREVIOUS_SPOT"

        return False

    adjusted_previous = previous_spot / factor

    if pd.isna(adjusted_previous) or adjusted_previous <= 0:

        record["CORPORATE_ACTION_STATUS"] = (
            "INVALID_ADJUSTED_PREVIOUS_SPOT"
        )

        record["CALC_STATUS"] = "INVALID_PREVIOUS_SPOT"

        return False

    record["CORPORATE_ACTION_FACTOR"] = factor

    record["CORPORATE_ACTION_TYPE"] = action["action_type"]

    record["CORPORATE_ACTION_STATUS"] = action["status"]

    record["ADJUSTED_PREVIOUS_SPOT"] = adjusted_previous

    return True


# ------------------------------------------------------------
# BUILD SPOT FEATURES
# ------------------------------------------------------------

def build_spot_features(
    cm_current: Path,
    cm_previous: Path,
    fo_current: Path,
    corporate_actions: pd.DataFrame,
) -> pd.DataFrame:

    current, current_date = load_cash_file(
        cm_current
    )

    previous, previous_date = load_cash_file(
        cm_previous
    )

    futures_symbols, futures_date = (
        load_current_futures_symbols(fo_current)
    )

    # --------------------------------------------------------
    # DATE VALIDATION
    # --------------------------------------------------------

    if current_date != futures_date:
        raise ValueError(
            "Current CM and FO trade dates do not match."
        )

    if current_date <= previous_date:
        raise ValueError(
            "Current CM date must be after previous CM date."
        )

    # --------------------------------------------------------
    # DUPLICATE IDENTITY COUNTS
    # --------------------------------------------------------

    current_symbol_counts = (
        current["SYMBOL_KEY"].value_counts()
    )

    current_isin_counts = (
        current["ISIN_KEY"].dropna().value_counts()
    )

    previous_symbol_counts = (
        previous["SYMBOL_KEY"].value_counts()
    )

    previous_isin_counts = (
        previous["ISIN_KEY"].dropna().value_counts()
    )

    # --------------------------------------------------------
    # UNAMBIGUOUS LOOKUP TABLES
    # --------------------------------------------------------

    previous_by_isin = {
        isin: group.iloc[0]
        for isin, group in previous.dropna(
            subset=["ISIN_KEY"]
        ).groupby("ISIN_KEY")
        if len(group) == 1
    }

    previous_by_symbol = {
        symbol: group.iloc[0]
        for symbol, group in previous.groupby("SYMBOL_KEY")
        if len(group) == 1
    }

    current_by_symbol = {
        symbol: group.iloc[0]
        for symbol, group in current.groupby("SYMBOL_KEY")
        if len(group) == 1
    }

    output_rows = []

    # --------------------------------------------------------
    # PROCESS ACTUAL FUTSTK UNIVERSE
    # --------------------------------------------------------

    for symbol in futures_symbols:

        record = new_record(
            symbol,
            current_date,
            previous_date,
        )

        # ----------------------------------------------------
        # CURRENT SYMBOL DUPLICATE CHECK
        # ----------------------------------------------------

        if current_symbol_counts.get(symbol, 0) != 1:

            record["IDENTITY_STATUS"] = (
                "DUPLICATE_CURRENT_SYMBOL"
            )

            record["CALC_STATUS"] = "INVALID"

            output_rows.append(record)
            continue

        current_row = current_by_symbol[symbol]

        isin = current_row["ISIN_KEY"]
        spot = current_row["SPOT_PRICE"]

        record["ISIN"] = isin
        record["SPOT"] = spot

        # ----------------------------------------------------
        # CURRENT SPOT VALIDATION
        # ----------------------------------------------------

        if pd.isna(spot) or spot <= 0:

            record["IDENTITY_STATUS"] = (
                "INVALID_CURRENT_SPOT"
            )

            record["CALC_STATUS"] = "INVALID"

            output_rows.append(record)
            continue

        if pd.isna(isin):

            record["IDENTITY_STATUS"] = (
                "CURRENT_ISIN_MISSING"
            )

            record["CALC_STATUS"] = "NOT_AVAILABLE"

            output_rows.append(record)
            continue

        if current_isin_counts.get(isin, 0) > 1:

            record["IDENTITY_STATUS"] = (
                "DUPLICATE_CURRENT_ISIN"
            )

            record["CALC_STATUS"] = "INVALID"

            output_rows.append(record)
            continue

        # ----------------------------------------------------
        # FIND PREVIOUS SECURITY BY ISIN
        # ----------------------------------------------------

        previous_isin_count = (
            previous_isin_counts.get(isin, 0)
        )

        old = None

        # ----------------------------------------------------
        # CASE A: SAME ISIN
        # ----------------------------------------------------

        if previous_isin_count == 1:

            old = previous_by_isin[isin]

            record["PREVIOUS_SYMBOL"] = old["SYMBOL_KEY"]
            record["PREVIOUS_ISIN"] = old["ISIN_KEY"]
            record["PREVIOUS_SPOT"] = old["SPOT_PRICE"]

            previous_spot = old["SPOT_PRICE"]

            action = find_corporate_action(
                corporate_actions,
                symbol,
                old["ISIN_KEY"],
                isin,
                previous_date,
                current_date,
            )

            if action["found"]:

                if not apply_corporate_action(
                    record,
                    action,
                    previous_spot,
                ):

                    record["IDENTITY_STATUS"] = (
                        "CORPORATE_ACTION_UNVERIFIED"
                    )

                    output_rows.append(record)
                    continue

                record["IDENTITY_STATUS"] = (
                    "CORPORATE_ACTION_ADJUSTED"
                )

            else:

                record["ADJUSTED_PREVIOUS_SPOT"] = previous_spot

                record["CORPORATE_ACTION_FACTOR"] = 1.0

                record["CORPORATE_ACTION_TYPE"] = "NONE"

                record["CORPORATE_ACTION_STATUS"] = (
                    "NO_ACTION_REQUIRED"
                )

                record["IDENTITY_STATUS"] = (
                    "SAME_SYMBOL_SAME_ISIN"
                )

            if (
                pd.isna(record["ADJUSTED_PREVIOUS_SPOT"])
                or record["ADJUSTED_PREVIOUS_SPOT"] <= 0
            ):

                record["CALC_STATUS"] = (
                    "INVALID_PREVIOUS_SPOT"
                )

                output_rows.append(record)
                continue

        # ----------------------------------------------------
        # CASE B: DIFFERENT ISIN
        # ----------------------------------------------------

        elif previous_isin_count > 1:

            record["IDENTITY_STATUS"] = (
                "DUPLICATE_PREVIOUS_ISIN"
            )

            record["CALC_STATUS"] = "INVALID"

            output_rows.append(record)
            continue

        else:

            previous_symbol_count = (
                previous_symbol_counts.get(symbol, 0)
            )

            if previous_symbol_count > 1:

                record["IDENTITY_STATUS"] = (
                    "DUPLICATE_PREVIOUS_SYMBOL"
                )

                record["CALC_STATUS"] = "INVALID"

                output_rows.append(record)
                continue

            if previous_symbol_count == 0:

                record["IDENTITY_STATUS"] = (
                    "NO_PREVIOUS_IDENTITY"
                )

                record["CALC_STATUS"] = "NO_HISTORY"

                output_rows.append(record)
                continue

            # Same symbol, but previous ISIN differs.
            old = previous_by_symbol[symbol]

            previous_isin = old["ISIN_KEY"]
            previous_spot = old["SPOT_PRICE"]

            record["PREVIOUS_SYMBOL"] = old["SYMBOL_KEY"]
            record["PREVIOUS_ISIN"] = previous_isin

            # Preserve the actual previous source price.
            record["PREVIOUS_SPOT"] = previous_spot

            action = find_corporate_action(
                corporate_actions,
                symbol,
                previous_isin,
                isin,
                previous_date,
                current_date,
            )

            if not action["found"]:

                record["IDENTITY_STATUS"] = (
                    "SAME_SYMBOL_DIFFERENT_ISIN"
                )

                record["CORPORATE_ACTION_STATUS"] = (
                    "NO_VERIFIED_ACTION"
                )

                record["CALC_STATUS"] = (
                    "IDENTITY_MISMATCH"
                )

                output_rows.append(record)
                continue

            if not apply_corporate_action(
                record,
                action,
                previous_spot,
            ):

                record["IDENTITY_STATUS"] = (
                    "CORPORATE_ACTION_UNVERIFIED"
                )

                output_rows.append(record)
                continue

            record["IDENTITY_STATUS"] = (
                "CORPORATE_ACTION_ADJUSTED"
            )

        # ----------------------------------------------------
        # CALCULATE M_O_M
        # ----------------------------------------------------

        adjusted_previous = record[
            "ADJUSTED_PREVIOUS_SPOT"
        ]

        if (
            pd.isna(adjusted_previous)
            or adjusted_previous <= 0
        ):

            record["CALC_STATUS"] = (
                "INVALID_PREVIOUS_SPOT"
            )

            output_rows.append(record)
            continue

        # Original M_O_M formula, using adjusted previous price.
        record["M_O_M_PCT"] = (
            (spot - adjusted_previous)
            / adjusted_previous
        ) * 100

        record["CALC_STATUS"] = "VALID"

        output_rows.append(record)

    return pd.DataFrame(output_rows)


# ------------------------------------------------------------
# OUTPUT VALIDATION
# ------------------------------------------------------------

def validate_output(
    result: pd.DataFrame,
) -> None:

    if result.empty:
        raise ValueError(
            "No spot feature records were produced."
        )

    if result["SYMBOL"].duplicated().any():
        raise ValueError(
            "Duplicate output symbols found."
        )

    valid = result["CALC_STATUS"].eq("VALID")

    # Valid calculations must have both prices.
    if result.loc[
        valid,
        "SPOT",
    ].isna().any():

        raise ValueError(
            "Valid records contain missing current spot."
        )

    if result.loc[
        valid,
        "ADJUSTED_PREVIOUS_SPOT",
    ].isna().any():

        raise ValueError(
            "Valid records contain missing adjusted previous spot."
        )

    if result.loc[
        valid,
        "ADJUSTED_PREVIOUS_SPOT",
    ].le(0).any():

        raise ValueError(
            "Valid records contain non-positive adjusted previous spot."
        )

    if result.loc[
        valid,
        "M_O_M_PCT",
    ].isna().any():

        raise ValueError(
            "Valid M_O_M records contain missing values."
        )

    # Non-valid records must not contain M_O_M.
    if result.loc[
        ~valid,
        "M_O_M_PCT",
    ].notna().any():

        raise ValueError(
            "Non-valid records contain M_O_M values."
        )

    # Independently recalculate M_O_M for validation.
    expected = (
        (
            result.loc[valid, "SPOT"].astype(float)
            - result.loc[valid, "ADJUSTED_PREVIOUS_SPOT"].astype(float)
        )
        / result.loc[valid, "ADJUSTED_PREVIOUS_SPOT"].astype(float)
    ) * 100

    actual = result.loc[
        valid,
        "M_O_M_PCT",
    ].astype(float)

    difference = (expected - actual).abs()

    if difference.gt(1e-9).any():

        raise ValueError(
            "Independent M_O_M recalculation failed."
        )

    # Corporate-action calculations must have verified factor.
    ca_rows = result["IDENTITY_STATUS"].eq(
        "CORPORATE_ACTION_ADJUSTED"
    )

    if result.loc[
        ca_rows,
        "CORPORATE_ACTION_FACTOR",
    ].isna().any():

        raise ValueError(
            "Corporate-action rows contain missing factors."
        )

    if result.loc[
        ca_rows,
        "CORPORATE_ACTION_STATUS",
    ].ne("VERIFIED_ADJUSTMENT_APPLIED").any():

        raise ValueError(
            "Corporate-action rows contain unverified status."
        )


# ------------------------------------------------------------
# MAIN
# ------------------------------------------------------------

def main() -> int:

    print("=" * 72)
    print("ROLLOVERFORGE | SPOT FEATURES + CORPORATE ACTIONS")
    print("=" * 72)

    try:

        # ----------------------------------------------------
        # RESOLVE INPUTS
        # ----------------------------------------------------

        (
            cm_current,
            cm_previous,
            fo_current,
            output_file,
        ) = resolve_input_files()

        # ----------------------------------------------------
        # NO OVERWRITE PROTECTION
        # ----------------------------------------------------

        if output_file.exists():

            raise FileExistsError(
                f"Output already exists. Will not overwrite:\n"
                f"{output_file}"
            )

        # ----------------------------------------------------
        # LOAD VERIFIED CORPORATE ACTION MASTER
        # ----------------------------------------------------

        corporate_actions = load_corporate_action_master()

        # ----------------------------------------------------
        # BUILD FEATURES
        # ----------------------------------------------------

        result = build_spot_features(
            cm_current,
            cm_previous,
            fo_current,
            corporate_actions,
        )

        # ----------------------------------------------------
        # VALIDATE
        # ----------------------------------------------------

        validate_output(result)

        # ----------------------------------------------------
        # SAVE
        # ----------------------------------------------------

        OUTPUT_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        result.to_csv(
            output_file,
            index=False,
        )

        # ----------------------------------------------------
        # SUMMARY
        # ----------------------------------------------------

        print("\n" + "=" * 72)
        print("SPOT FEATURES COMPLETED")
        print("=" * 72)

        print(
            f"\nTrade date: "
            f"{result['TRADE_DATE'].iloc[0]}"
        )

        print(
            f"Previous date: "
            f"{result['PREVIOUS_TRADE_DATE'].iloc[0]}"
        )

        print(
            f"FUTSTK symbols processed: {len(result)}"
        )

        print("\nIDENTITY STATUS:")

        print(
            result["IDENTITY_STATUS"]
            .value_counts(dropna=False)
            .to_string()
        )

        print("\nCALCULATION STATUS:")

        print(
            result["CALC_STATUS"]
            .value_counts(dropna=False)
            .to_string()
        )

        print("\nCORPORATE ACTION STATUS:")

        print(
            result["CORPORATE_ACTION_STATUS"]
            .value_counts(dropna=False)
            .to_string()
        )

        # ----------------------------------------------------
        # BOSCHLTD SPECIFIC DIAGNOSTIC
        # ----------------------------------------------------

        bosch = result.loc[
            result["SYMBOL"].eq("BOSCHLTD")
        ]

        if not bosch.empty:

            print("\nBOSCHLTD CORPORATE ACTION CHECK:")

            print(
                bosch[
                    [
                        "ISIN",
                        "PREVIOUS_ISIN",
                        "SPOT",
                        "PREVIOUS_SPOT",
                        "CORPORATE_ACTION_FACTOR",
                        "ADJUSTED_PREVIOUS_SPOT",
                        "M_O_M_PCT",
                        "IDENTITY_STATUS",
                        "CALC_STATUS",
                    ]
                ].to_string(index=False)
            )

        # ----------------------------------------------------
        # SAMPLE FEATURES
        # ----------------------------------------------------

        print("\nSAMPLE FEATURES:")

        print(
            result[
                [
                    "SYMBOL",
                    "SPOT",
                    "PREVIOUS_SPOT",
                    "ADJUSTED_PREVIOUS_SPOT",
                    "CORPORATE_ACTION_FACTOR",
                    "M_O_M_PCT",
                    "IDENTITY_STATUS",
                    "CALC_STATUS",
                ]
            ]
            .head(10)
            .to_string(index=False)
        )

        # ----------------------------------------------------
        # FINAL
        # ----------------------------------------------------

        print(f"\nOUTPUT SAVED: {output_file}")

        print("SOURCE CSV FILES: NOT MODIFIED")

        print("CORPORATE ACTION MASTER: NOT MODIFIED")

        print("ORIGINAL OUTPUT: NOT OVERWRITTEN")

        print("INDEPENDENT M_O_M VALIDATION: PASSED")

        print("\nSPOT FEATURES COMPLETED SUCCESSFULLY")

        return 0

    except Exception as exc:

        print(f"\n[ERROR] {exc}")

        return 1


if __name__ == "__main__":
    sys.exit(main())
