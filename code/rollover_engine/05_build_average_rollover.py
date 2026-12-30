
from pathlib import Path
import re
import sys

import pandas as pd


# ============================================================
# ROLLOVERFORGE
# 05 | BUILD AVERAGE ROLLOVER
#
# Purpose:
#   1. Discover the latest current rollover percentage file.
#   2. Discover the six latest historical cleaned FO snapshots.
#   3. Calculate three-expiry rollover for each historical month.
#   4. Match historical results to the current stock universe.
#   5. Calculate six-month average rollover.
#
# Main report formula:
#   AVG_ROLL_6M = Average of six valid monthly percentages.
#
# Important:
#   AVG_ROLL_6M is populated only when all six months are valid.
#   Missing OI is never treated as zero.
#   Source files are read-only.
#   Existing output is never overwritten.
#   Trading dates are discovered dynamically.
# ============================================================


# ------------------------------------------------------------
# SECTION 1: PROJECT PATHS
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = (
    PROJECT_ROOT
    / "data"
    / "November_sheet_data"
)

FEATURES_DIR = (
    DATA_ROOT
    / "05_ROLLOVER_FEATURES"
)

HISTORY_DIR = (
    DATA_ROOT
    / "03_CLEAN"
    / "FO_last_six_month"
    / "FUTURES"
)

HISTORY_MONTHS = 6


# ------------------------------------------------------------
# SECTION 2: DISCOVER CURRENT ROLLOVER FILE
# ------------------------------------------------------------

def discover_current_rollover_file():

    if not FEATURES_DIR.is_dir():
        raise FileNotFoundError(
            f"Features directory does not exist: {FEATURES_DIR}"
        )

    pattern = re.compile(
        r"rollover_percentage_(20\d{6})\.csv"
    )

    candidates = []

    for path in FEATURES_DIR.glob(
        "rollover_percentage_*.csv"
    ):

        match = pattern.fullmatch(path.name)

        if not match:
            continue

        trade_date = pd.to_datetime(
            match.group(1),
            format="%Y%m%d",
            errors="raise",
        )

        candidates.append(
            (trade_date, path)
        )

    if not candidates:
        raise FileNotFoundError(
            "No valid current rollover percentage file found.\n"
            f"Directory: {FEATURES_DIR}"
        )

    latest_date = max(
        date for date, _ in candidates
    )

    latest_files = [
        path
        for date, path in candidates
        if date == latest_date
    ]

    if len(latest_files) != 1:
        raise ValueError(
            "Multiple current rollover files found for "
            f"{latest_date.date()}"
        )

    return latest_files[0]


# ------------------------------------------------------------
# SECTION 3: DISCOVER SIX HISTORICAL FO SNAPSHOTS
# ------------------------------------------------------------

def discover_history_files(current_date):

    if not HISTORY_DIR.is_dir():
        raise FileNotFoundError(
            f"Historical futures directory does not exist: "
            f"{HISTORY_DIR}"
        )

    pattern = re.compile(
        r"fo_futures_(?:latest_)?(20\d{6})\.csv"
    )

    candidates = []

    for path in HISTORY_DIR.glob("fo_futures_*.csv"):

        match = pattern.fullmatch(path.name)

        if not match:
            continue

        trade_date = pd.to_datetime(
            match.group(1),
            format="%Y%m%d",
            errors="raise",
        )

        # Historical snapshots must precede current date.
        if trade_date >= current_date:
            continue

        candidates.append(
            (trade_date, path)
        )

    if not candidates:
        raise FileNotFoundError(
            "No historical FO snapshots found before "
            f"{current_date.date()}.\n"
            f"Directory: {HISTORY_DIR}"
        )

    # Sort chronologically.
    candidates.sort(
        key=lambda item: item[0]
    )

    # Prevent duplicate trading dates.
    dates = [
        date
        for date, _ in candidates
    ]

    if len(dates) != len(set(dates)):
        raise ValueError(
            "Multiple historical FO files found "
            "for the same trading date."
        )

    if len(candidates) < HISTORY_MONTHS:
        raise ValueError(
            f"Expected {HISTORY_MONTHS} historical snapshots, "
            f"found {len(candidates)}."
        )

    # Select the six most recent historical snapshots.
    selected = candidates[-HISTORY_MONTHS:]

    print("\nSELECTED HISTORICAL SNAPSHOTS:")

    for date, path in selected:
        print(
            f"{date.date()} | {path.name}"
        )

    return [
        path
        for _, path in selected
    ]


# ------------------------------------------------------------
# SECTION 4: HELPER FUNCTIONS
# ------------------------------------------------------------

def normalize_text(series):

    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace({
            "": pd.NA,
            "NAN": pd.NA,
            "NONE": pd.NA,
        })
    )


def convert_oi(series):

    # Remove thousands separators before conversion.

    cleaned = (
        series.astype("string")
        .str.strip()
        .str.replace(",", "", regex=False)
    )

    return pd.to_numeric(
        cleaned,
        errors="coerce",
    )


def get_trade_date(path):

    # Example:
    # fo_futures_20261123.csv

    match = re.fullmatch(
        r"fo_futures_(?:latest_)?(20\d{6})\.csv",
        path.name,
    )

    if not match:
        raise ValueError(
            f"Cannot identify trading date: {path.name}"
        )

    return pd.to_datetime(
        match.group(1),
        format="%Y%m%d",
    )

def get_current_rollover_date(path):

    match = re.fullmatch(
        r"rollover_percentage_(20\d{6})\.csv",
        path.name,
    )

    if not match:
        raise ValueError(
            f"Cannot identify rollover trading date: {path.name}"
        )

    return pd.to_datetime(
        match.group(1),
        format="%Y%m%d",
    )
# ------------------------------------------------------------
# SECTION 5: LOAD CURRENT STOCK UNIVERSE
# ------------------------------------------------------------

def load_current_universe(current_rollover_file):

    if not current_rollover_file.is_file():
        raise FileNotFoundError(
            current_rollover_file
        )

    df = pd.read_csv(
        current_rollover_file,
        dtype={"SYMBOL": "string"},
    )

    required = {
        "TRADE_DATE",
        "SYMBOL",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            "Missing current universe columns: "
            f"{sorted(missing)}"
        )

    df["SYMBOL"] = normalize_text(
        df["SYMBOL"]
    )

    dates = (
        pd.to_datetime(
            df["TRADE_DATE"],
            errors="coerce",
        )
        .dropna()
        .dt.normalize()
        .unique()
    )

    if len(dates) != 1:
        raise ValueError(
            "Current rollover file must contain "
            "exactly one trading date."
        )

    if df["SYMBOL"].isna().any():
        raise ValueError(
            "Blank symbols in current universe."
        )

    if df["SYMBOL"].duplicated().any():
        raise ValueError(
            "Duplicate symbols in current universe."
        )

    symbols = sorted(
        df["SYMBOL"].tolist()
    )

    current_date = pd.Timestamp(
        dates[0]
    )

    # Verify that filename date and data date match.
    filename_date = get_current_rollover_date(
        current_rollover_file
    )

    if filename_date.normalize() != current_date:
        raise ValueError(
            "Current rollover filename date does not "
            "match the TRADE_DATE inside the file."
        )

    return symbols, current_date


# ------------------------------------------------------------
# SECTION 6: CALCULATE ONE HISTORICAL MONTH
# ------------------------------------------------------------

def calculate_monthly_rollover(
    path,
    current_universe,
):

    if not path.is_file():
        raise FileNotFoundError(path)

    trade_date = get_trade_date(path)

    print(
        f"\nProcessing: {path.name} | "
        f"Trade date: {trade_date.date()}"
    )

    df = pd.read_csv(
        path,
        low_memory=False,
        dtype={
            "INSTRUMENT": "string",
            "SYMBOL": "string",
            "EXP_DATE": "string",
            "OPEN_INT*": "string",
        },
    )

    required = {
        "INSTRUMENT",
        "SYMBOL",
        "EXP_DATE",
        "OPEN_INT*",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"{path.name}: missing columns "
            f"{sorted(missing)}"
        )

    # Keep only stock futures.

    df["INSTRUMENT"] = normalize_text(
        df["INSTRUMENT"]
    )

    df["SYMBOL"] = normalize_text(
        df["SYMBOL"]
    )

    df = df.loc[
        df["INSTRUMENT"].eq("FUTSTK")
    ].copy()

    if df.empty:
        raise ValueError(
            f"{path.name}: no FUTSTK records found."
        )

    if df["SYMBOL"].isna().any():
        raise ValueError(
            f"{path.name}: blank FUTSTK symbols found."
        )

    # Convert expiry to date.

    df["EXPIRY_DATE"] = pd.to_datetime(
        df["EXP_DATE"],
        errors="coerce",
    ).dt.normalize()

    if df["EXPIRY_DATE"].isna().any():
        raise ValueError(
            f"{path.name}: invalid expiry dates found."
        )

    # Convert OI to numeric.

    df["OPEN_INTEREST"] = convert_oi(
        df["OPEN_INT*"]
    )

    # Check one record per symbol and expiry.

    duplicates = df.duplicated(
        subset=["SYMBOL", "EXPIRY_DATE"],
        keep=False,
    )

    if duplicates.any():

        examples = df.loc[
            duplicates,
            ["SYMBOL", "EXPIRY_DATE"],
        ].head(10)

        raise ValueError(
            f"{path.name}: duplicate futures contracts:\n"
            + examples.to_string(index=False)
        )

    # Keep expiry dates on or after snapshot trading date.
    # Expiry-day contracts remain eligible.

    eligible = df.loc[
        df["EXPIRY_DATE"].ge(trade_date)
    ].copy()

    # Historical data may not contain every current F&O stock.

    historical_symbols = set(
        df["SYMBOL"].dropna()
    )

    eligible = eligible.sort_values(
        ["SYMBOL", "EXPIRY_DATE"]
    )

    records = []

    # Process each stock in the current universe.

    for symbol in current_universe:

        row = {
            "SYMBOL": symbol,
            "ELIGIBLE_EXPIRY_COUNT": 0,
            "ROLLOVER_PCT": None,
            "MONTH_STATUS": None,
        }

        # Check whether stock existed in this snapshot.

        if symbol not in historical_symbols:

            row["MONTH_STATUS"] = "NOT_IN_SNAPSHOT"

            records.append(row)
            continue

        contracts = eligible.loc[
            eligible["SYMBOL"].eq(symbol)
        ].sort_values(
            "EXPIRY_DATE"
        )

        expiry_count = len(contracts)

        row["ELIGIBLE_EXPIRY_COUNT"] = expiry_count

        # No eligible expiry contract.

        if expiry_count == 0:

            row["MONTH_STATUS"] = "NO_ELIGIBLE_EXPIRY"

            records.append(row)
            continue

        # Three expiry contracts are mandatory.

        if expiry_count < 3:

            row["MONTH_STATUS"] = "INSUFFICIENT_EXPIRIES"

            records.append(row)
            continue

        # Select Current, Next and Far contracts.

        first_three = contracts.head(3)

        oi = first_three[
            "OPEN_INTEREST"
        ].tolist()

        # All three OI values must be present and non-negative.

        valid_oi = all(
            pd.notna(value) and value >= 0
            for value in oi
        )

        if not valid_oi:

            row["MONTH_STATUS"] = "INVALID_OI"

            records.append(row)
            continue

        current_oi, next_oi, far_oi = oi

        total_oi = (
            current_oi
            + next_oi
            + far_oi
        )

        if total_oi <= 0:

            row["MONTH_STATUS"] = "ZERO_TOTAL_OI"

            records.append(row)
            continue

        # Original three-expiry rollover formula.

        rollover_pct = (
            (next_oi + far_oi)
            / total_oi
        ) * 100

        row["ROLLOVER_PCT"] = rollover_pct

        row["MONTH_STATUS"] = "VALID"

        records.append(row)

    return pd.DataFrame(records)


# ------------------------------------------------------------
# SECTION 7: BUILD SIX-MONTH DATASET
# ------------------------------------------------------------

def build_historical_dataset(
    current_universe,
    history_files,
):

    result = pd.DataFrame({
        "SYMBOL": current_universe
    })

    rollover_columns = []
    status_columns = []
    count_columns = []

    for filename in history_files:

        path = filename

        monthly = calculate_monthly_rollover(
            path,
            current_universe,
        )

        trade_date = get_trade_date(path)

        month_label = trade_date.strftime(
            "%b_%Y"
        ).upper()

        rollover_column = (
            f"ROLLOVER_{month_label}"
        )

        status_column = (
            f"STATUS_{month_label}"
        )

        count_column = (
            f"EXPIRIES_{month_label}"
        )

        monthly = monthly.rename(
            columns={
                "ROLLOVER_PCT": rollover_column,
                "MONTH_STATUS": status_column,
                "ELIGIBLE_EXPIRY_COUNT": count_column,
            }
        )

        # Match the month to the current stock universe.

        result = result.merge(
            monthly[
                [
                    "SYMBOL",
                    rollover_column,
                    status_column,
                    count_column,
                ]
            ],
            on="SYMBOL",
            how="left",
            validate="one_to_one",
        )

        # Missing history is not zero rollover.

        result[status_column] = (
            result[status_column]
            .fillna("NOT_IN_SNAPSHOT")
        )

        result[count_column] = (
            result[count_column]
            .fillna(0)
            .astype(int)
        )

        rollover_columns.append(
            rollover_column
        )

        status_columns.append(
            status_column
        )

        count_columns.append(
            count_column
        )

    return (
        result,
        rollover_columns,
        status_columns,
        count_columns,
    )


# ------------------------------------------------------------
# SECTION 8: CALCULATE AVERAGE ROLLOVER
# ------------------------------------------------------------

def calculate_average_rollover(
    df,
    rollover_columns,
):

    # Count only valid monthly rollover observations.

    df["VALID_MONTH_COUNT"] = (
        df[rollover_columns]
        .notna()
        .sum(axis=1)
    )

    # Diagnostic: average of all available valid months.
    # This may represent fewer than six months.

    df["AVG_ROLL_AVAILABLE"] = (
        df[rollover_columns]
        .mean(axis=1)
    )

    # Main report value: require all six valid months.

    df["AVG_ROLL_6M"] = pd.NA

    complete_history = (
        df["VALID_MONTH_COUNT"].eq(
            len(rollover_columns)
        )
    )

    df.loc[
        complete_history,
        "AVG_ROLL_6M",
    ] = df.loc[
        complete_history,
        rollover_columns,
    ].mean(axis=1)

    # Explain coverage of each stock.

    df["AVG_ROLL_STATUS"] = "NO_VALID_HISTORY"

    partial_history = (
        df["VALID_MONTH_COUNT"].gt(0)
        & ~complete_history
    )

    df.loc[
        partial_history,
        "AVG_ROLL_STATUS",
    ] = "PARTIAL_HISTORY"

    df.loc[
        complete_history,
        "AVG_ROLL_STATUS",
    ] = "VALID_6M"

    return df


# ------------------------------------------------------------
# SECTION 9: VALIDATE THE SIX-MONTH AVERAGE
# ------------------------------------------------------------

def validate_output(
    df,
    current_universe,
    rollover_columns,
):

    if len(rollover_columns) != HISTORY_MONTHS:
        raise ValueError(
            f"Expected {HISTORY_MONTHS} monthly columns."
        )

    if len(df) != len(current_universe):
        raise ValueError(
            "Output stock count does not match current universe."
        )

    if df["SYMBOL"].duplicated().any():
        raise ValueError(
            "Duplicate symbols in average rollover output."
        )

    # Valid count must match available observations.

    expected_count = (
        df[rollover_columns]
        .notna()
        .sum(axis=1)
    )

    if not df["VALID_MONTH_COUNT"].equals(
        expected_count
    ):
        raise ValueError(
            "Valid monthly observation count is incorrect."
        )

    # Full six-month average must exist only for six valid months.

    complete = df["VALID_MONTH_COUNT"].eq(
        HISTORY_MONTHS
    )

    if df.loc[
        complete,
        "AVG_ROLL_6M",
    ].isna().any():

        raise ValueError(
            "Six-month average missing for complete histories."
        )

    if df.loc[
        ~complete,
        "AVG_ROLL_6M",
    ].notna().any():

        raise ValueError(
            "Incomplete histories contain a six-month average."
        )

    # Validate all monthly percentages.

    for column in rollover_columns:

        valid_values = df[column].dropna()

        if not valid_values.between(0, 100).all():
            raise ValueError(
                f"Invalid rollover percentage in {column}."
            )

    # Independently verify six-month averages.

    expected_average = (
        df.loc[
            complete,
            rollover_columns,
        ].mean(axis=1)
    )

    actual_average = df.loc[
        complete,
        "AVG_ROLL_6M",
    ].astype(float)

    if not (
        (expected_average - actual_average)
        .abs()
        .lt(0.000001)
        .all()
    ):
        raise ValueError(
            "Six-month average calculation failed."
        )


# ------------------------------------------------------------
# SECTION 10: MAIN PROGRAM
# ------------------------------------------------------------

def main():

    print("=" * 72)
    print("ROLLOVERFORGE | AVERAGE ROLLOVER")
    print("=" * 72)

    try:

        # Step A: Discover latest current rollover file.

        current_file = (
            discover_current_rollover_file()
        )

        # Step B: Load current stock universe.

        current_universe, current_date = (
            load_current_universe(
                current_file
            )
        )

        # Step C: Discover six historical snapshots.

        history_files = discover_history_files(
            current_date
        )

        # Step D: Create date-specific output.

        output_file = (
            FEATURES_DIR
            / f"average_rollover_{current_date:%Y%m%d}.csv"
        )

        # Never overwrite an existing result.

        if output_file.exists():
            raise FileExistsError(
                f"Output already exists: {output_file}"
            )

        print("\nCURRENT INPUT FILE:", current_file)

        print(
            "\nCURRENT TRADE DATE:",
            current_date.date()
        )

        print(
            "\nCURRENT STOCK UNIVERSE:",
            len(current_universe)
        )

        # Step E: Calculate six historical months.

        (
            result,
            rollover_columns,
            status_columns,
            count_columns,
        ) = build_historical_dataset(
            current_universe,
            history_files,
        )

        # Step F: Calculate average rollover.

        result = calculate_average_rollover(
            result,
            rollover_columns,
        )

        # Step G: Validate all results.

        validate_output(
            result,
            current_universe,
            rollover_columns,
        )

        # Step H: Sort and save.

        result = result.sort_values(
            "SYMBOL"
        ).reset_index(drop=True)

        FEATURES_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        result.to_csv(
            output_file,
            index=False,
        )

        # ----------------------------------------------------
        # DISPLAY SUMMARY
        # ----------------------------------------------------

        print("\nHISTORICAL MONTH STATUS:")

        for column in status_columns:

            print(f"\n{column}")

            print(
                result[column]
                .value_counts()
                .to_string()
            )

        print("\nAVERAGE ROLLOVER STATUS:")

        print(
            result["AVG_ROLL_STATUS"]
            .value_counts()
            .to_string()
        )

        print("\nVALID MONTH COUNT:")

        print(
            result["VALID_MONTH_COUNT"]
            .value_counts()
            .sort_index()
            .to_string()
        )

        print("\nSAMPLE STOCK RESULTS:")

        sample_symbols = [
            "ASHOKLEY",
            "BAJAJ-AUTO",
            "BHARATFORG",
            "IEX",
            "INOXWIND",
            "IREDA",
        ]

        display_columns = [
            "SYMBOL",
            *rollover_columns,
            "VALID_MONTH_COUNT",
            "AVG_ROLL_AVAILABLE",
            "AVG_ROLL_6M",
            "AVG_ROLL_STATUS",
        ]

        sample = result.loc[
            result["SYMBOL"].isin(sample_symbols),
            display_columns,
        ]

        print(
            sample.to_string(index=False)
        )

        print("\nOUTPUT SAVED:", output_file)

        print("SOURCE FILES: NOT MODIFIED")

        print("VALIDATION: PASSED")

        return 0

    except Exception as exc:

        print("\n[ERROR]", exc)

        return 1


if __name__ == "__main__":
    sys.exit(main())
