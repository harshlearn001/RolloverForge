
from pathlib import Path
import re
import sys

import pandas as pd


# ============================================================
# ROLLOVERFORGE
# 07 | BUILD AVERAGE ROLLOVER COST
#
# Purpose:
#   1. Read six historical NSE futures snapshots.
#   2. Select Current and Next expiry contracts.
#   3. Calculate monthly rollover cost.
#   4. Calculate six-month average rollover cost.
#
# Formula:
#   COST % = (NEXT CLOSE - CURRENT CLOSE)
#            / CURRENT CLOSE * 100
#
# AVG_COST_6M requires six valid monthly observations.
#
# Source files are read-only.
# Existing output is never overwritten.
# ============================================================


# ------------------------------------------------------------
# SECTION 1: PROJECT PATHS
# ------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = PROJECT_ROOT / "data" / "November_sheet_data"

CLEAN_DIR = DATA_ROOT / "03_CLEAN"

FEATURES_DIR = DATA_ROOT / "05_ROLLOVER_FEATURES"


# Current stock universe and cost validation
CURRENT_COST_FILE = (
    FEATURES_DIR / "rollover_cost_20261229.csv"
)


# Historical futures directory
HISTORY_DIR = (
    CLEAN_DIR / "FO_last_six_month" / "FUTURES"
)


# Six historical snapshots, oldest to newest
HISTORY_FILES = [
    "fo_futures_20260630.csv",
    "fo_futures_20260728.csv",
    "fo_futures_20260825.csv",
    "fo_futures_20260929.csv",
    "fo_futures_20261027.csv",
    "fo_futures_20261123.csv",
]


# New output
OUTPUT_FILE = (
    FEATURES_DIR / "average_rollover_cost_20261229.csv"
)

# ------------------------------------------------------------
# SECTION 2: HELPER FUNCTIONS
# ------------------------------------------------------------

def normalize_text(series):

    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace({"": pd.NA, "NAN": pd.NA, "NONE": pd.NA})
    )


def get_trade_date(path):

    # Example:
    # fo_futures_20260526.csv

    match = re.search(
        r"(20\d{6})",
        path.name,
    )

    if not match:
        raise ValueError(
            f"Cannot identify trade date: {path.name}"
        )

    return pd.to_datetime(
        match.group(1),
        format="%Y%m%d",
    )


# ------------------------------------------------------------
# SECTION 3: LOAD CURRENT STOCK UNIVERSE
# ------------------------------------------------------------

def load_current_universe():

    if not CURRENT_COST_FILE.is_file():
        raise FileNotFoundError(
            CURRENT_COST_FILE
        )

    df = pd.read_csv(
        CURRENT_COST_FILE,
        dtype={"SYMBOL": "string"},
    )

    required = {
        "TRADE_DATE",
        "SYMBOL",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"Missing columns: {sorted(missing)}"
        )

    df["SYMBOL"] = normalize_text(df["SYMBOL"])

    if df["SYMBOL"].isna().any():
        raise ValueError("Blank stock symbols found.")

    if df["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate current stock symbols.")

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
            "Current cost file must contain one trading date."
        )

    return sorted(df["SYMBOL"].tolist()), pd.Timestamp(dates[0])


# ------------------------------------------------------------
# SECTION 4: LOAD ONE HISTORICAL FUTURES FILE
# ------------------------------------------------------------

def load_historical_futures(path, trade_date):

    if not path.is_file():
        raise FileNotFoundError(path)

    df = pd.read_csv(
        path,
        low_memory=False,
        dtype={
            "INSTRUMENT": "string",
            "SYMBOL": "string",
            "EXP_DATE": "string",
        },
    )

    required = {
        "INSTRUMENT",
        "SYMBOL",
        "EXP_DATE",
        "CLOSE_PRICE",
    }

    missing = required - set(df.columns)

    if missing:
        raise ValueError(
            f"{path.name}: missing columns {sorted(missing)}"
        )

    # Keep stock futures only.
    df["INSTRUMENT"] = normalize_text(
        df["INSTRUMENT"]
    )

    df["SYMBOL"] = normalize_text(
        df["SYMBOL"]
    )

    df = df.loc[
        df["INSTRUMENT"].eq("FUTSTK")
    ].copy()

    if df["SYMBOL"].isna().any():
        raise ValueError(
            f"{path.name}: blank FUTSTK symbols."
        )

    # Convert expiry date.
    df["EXPIRY_DATE"] = pd.to_datetime(
        df["EXP_DATE"],
        errors="coerce",
    ).dt.normalize()

    if df["EXPIRY_DATE"].isna().any():
        raise ValueError(
            f"{path.name}: invalid expiry dates."
        )

    # Convert futures close to numeric.
    df["CLOSE_PRICE"] = pd.to_numeric(
        df["CLOSE_PRICE"],
        errors="coerce",
    )

    # Check duplicate contracts.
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
            f"{path.name}: duplicate contracts found:\n"
            + examples.to_string(index=False)
        )

    # Expiry-day contracts remain eligible.
    eligible = df.loc[
        df["EXPIRY_DATE"].ge(trade_date)
    ].copy()

    return df, eligible


# ------------------------------------------------------------
# SECTION 5: CALCULATE ONE HISTORICAL MONTH
# ------------------------------------------------------------

def calculate_monthly_cost(
    path,
    current_universe,
):

    trade_date = get_trade_date(path)

    print(
        f"\nProcessing: {path.name} | "
        f"Trade date: {trade_date.date()}"
    )

    all_futures, eligible = load_historical_futures(
        path,
        trade_date,
    )

    # Identify the historical stocks available.
    historical_symbols = set(
        all_futures["SYMBOL"].dropna()
    )

    # Sort contracts by expiry.
    eligible = eligible.sort_values(
        ["SYMBOL", "EXPIRY_DATE"]
    )

    records = []

    # Process every stock in the current 218-stock universe.
    for symbol in current_universe:

        row = {
            "SYMBOL": symbol,

            "ELIGIBLE_EXPIRY_COUNT": 0,

            "CURRENT_EXPIRY": None,
            "CURRENT_CLOSE": None,

            "NEXT_EXPIRY": None,
            "NEXT_CLOSE": None,

            "ROLLOVER_COST_PCT": None,
            "MONTH_STATUS": None,
        }

        # Check whether the stock existed in this snapshot.
        if symbol not in historical_symbols:

            row["MONTH_STATUS"] = "NOT_IN_SNAPSHOT"

            records.append(row)
            continue

        contracts = eligible.loc[
            eligible["SYMBOL"].eq(symbol)
        ].sort_values("EXPIRY_DATE")

        count = len(contracts)

        row["ELIGIBLE_EXPIRY_COUNT"] = count

        if count == 0:

            row["MONTH_STATUS"] = "NO_ELIGIBLE_EXPIRY"

            records.append(row)
            continue

        # First contract = Current month.
        current = contracts.iloc[0]

        row["CURRENT_EXPIRY"] = (
            current["EXPIRY_DATE"].strftime("%Y-%m-%d")
        )

        row["CURRENT_CLOSE"] = current["CLOSE_PRICE"]

        # Current futures close must be positive.
        if (
            pd.isna(current["CLOSE_PRICE"])
            or current["CLOSE_PRICE"] <= 0
        ):

            row["MONTH_STATUS"] = "INVALID_CURRENT_CLOSE"

            records.append(row)
            continue

        # Second contract = Next month.
        if count < 2:

            row["MONTH_STATUS"] = "INSUFFICIENT_EXPIRIES"

            records.append(row)
            continue

        next_contract = contracts.iloc[1]

        row["NEXT_EXPIRY"] = (
            next_contract["EXPIRY_DATE"].strftime("%Y-%m-%d")
        )

        row["NEXT_CLOSE"] = next_contract["CLOSE_PRICE"]

        # Next futures close must also be positive.
        if (
            pd.isna(next_contract["CLOSE_PRICE"])
            or next_contract["CLOSE_PRICE"] <= 0
        ):

            row["MONTH_STATUS"] = "INVALID_NEXT_CLOSE"

            records.append(row)
            continue

        # ----------------------------------------------------
        # MONTHLY ROLLOVER COST FORMULA
        # ----------------------------------------------------

        current_close = current["CLOSE_PRICE"]

        next_close = next_contract["CLOSE_PRICE"]

        rollover_cost = (
            (next_close - current_close)
            / current_close
        ) * 100

        row["ROLLOVER_COST_PCT"] = rollover_cost

        row["MONTH_STATUS"] = "VALID"

        records.append(row)

    return pd.DataFrame(records)


# ------------------------------------------------------------
# SECTION 6: BUILD SIX-MONTH HISTORICAL DATASET
# ------------------------------------------------------------

def build_history(current_universe):

    result = pd.DataFrame({
        "SYMBOL": current_universe
    })

    cost_columns = []
    status_columns = []

    for filename in HISTORY_FILES:

        path = HISTORY_DIR / filename

        monthly = calculate_monthly_cost(
            path,
            current_universe,
        )

        trade_date = get_trade_date(path)

        month_label = trade_date.strftime(
            "%b_%Y"
        ).upper()

        cost_column = f"COST_{month_label}"

        status_column = f"STATUS_{month_label}"

        current_expiry_column = (
            f"CURRENT_EXPIRY_{month_label}"
        )

        next_expiry_column = (
            f"NEXT_EXPIRY_{month_label}"
        )

        current_close_column = (
            f"CURRENT_CLOSE_{month_label}"
        )

        next_close_column = (
            f"NEXT_CLOSE_{month_label}"
        )

        # Rename monthly results.
        monthly = monthly.rename(
            columns={
                "ROLLOVER_COST_PCT": cost_column,
                "MONTH_STATUS": status_column,

                "CURRENT_EXPIRY": current_expiry_column,
                "NEXT_EXPIRY": next_expiry_column,

                "CURRENT_CLOSE": current_close_column,
                "NEXT_CLOSE": next_close_column,
            }
        )

        # Join the historical month to the current stock list.
        result = result.merge(
            monthly[
                [
                    "SYMBOL",
                    cost_column,
                    status_column,
                    current_expiry_column,
                    current_close_column,
                    next_expiry_column,
                    next_close_column,
                ]
            ],
            on="SYMBOL",
            how="left",
            validate="one_to_one",
        )

        result[status_column] = (
            result[status_column]
            .fillna("NOT_IN_SNAPSHOT")
        )

        cost_columns.append(cost_column)
        status_columns.append(status_column)

    return result, cost_columns, status_columns


# ------------------------------------------------------------
# SECTION 7: CALCULATE AVG. COST
# ------------------------------------------------------------

def calculate_average_cost(df, cost_columns):

    # Count the number of valid monthly cost observations.
    df["VALID_MONTH_COUNT"] = (
        df[cost_columns]
        .notna()
        .sum(axis=1)
    )

    # Diagnostic average using available valid months.
    df["AVG_COST_AVAILABLE"] = (
        df[cost_columns]
        .mean(axis=1)
    )

    # Main report value: require all six valid months.
    df["AVG_COST_6M"] = pd.NA

    complete_history = df["VALID_MONTH_COUNT"].eq(6)

    df.loc[
        complete_history,
        "AVG_COST_6M",
    ] = df.loc[
        complete_history,
        cost_columns,
    ].mean(axis=1)

    # Explain historical coverage.
    df["AVG_COST_STATUS"] = "NO_VALID_HISTORY"

    partial_history = (
        df["VALID_MONTH_COUNT"].gt(0)
        & ~complete_history
    )

    df.loc[
        partial_history,
        "AVG_COST_STATUS",
    ] = "PARTIAL_HISTORY"

    df.loc[
        complete_history,
        "AVG_COST_STATUS",
    ] = "VALID_6M"

    return df


# ------------------------------------------------------------
# SECTION 8: VALIDATE OUTPUT
# ------------------------------------------------------------

def validate_output(
    df,
    current_universe,
    cost_columns,
):

    if len(df) != len(current_universe):
        raise ValueError(
            "Output stock count does not match current universe."
        )

    if df["SYMBOL"].duplicated().any():
        raise ValueError(
            "Duplicate symbols in average cost output."
        )

    # Check valid monthly observation count.
    expected_count = (
        df[cost_columns]
        .notna()
        .sum(axis=1)
    )

    if not df["VALID_MONTH_COUNT"].equals(expected_count):
        raise ValueError(
            "Valid month count calculation failed."
        )

    # A six-month average requires exactly six observations.
    complete = df["VALID_MONTH_COUNT"].eq(6)

    if df.loc[
        complete, "AVG_COST_6M"
    ].isna().any():

        raise ValueError(
            "Six-month average is missing for complete history."
        )

    if df.loc[
        ~complete, "AVG_COST_6M"
    ].notna().any():

        raise ValueError(
            "Incomplete history contains a six-month average."
        )

    # Independently check the six-month average.
    expected_average = (
        df.loc[complete, cost_columns]
        .mean(axis=1)
    )

    actual_average = df.loc[
        complete, "AVG_COST_6M"
    ].astype(float)

    if not (
        (expected_average - actual_average)
        .abs()
        .lt(0.000001)
        .all()
    ):
        raise ValueError(
            "Average rollover cost calculation failed."
        )


# ------------------------------------------------------------
# SECTION 9: MAIN PROGRAM
# ------------------------------------------------------------

def main():

    print("=" * 72)
    print("ROLLOVERFORGE | AVERAGE ROLLOVER COST")
    print("=" * 72)

    try:

        # Never overwrite an existing output.
        if OUTPUT_FILE.exists():

            raise FileExistsError(
                f"Output already exists: {OUTPUT_FILE}"
            )

        # Step A: Load the current stock universe.
        current_universe, current_date = (
            load_current_universe()
        )

        print("\nCURRENT TRADE DATE:", current_date.date())

        print(
            "CURRENT STOCK UNIVERSE:",
            len(current_universe),
        )

        # Step B: Calculate historical monthly costs.
        result, cost_columns, status_columns = (
            build_history(current_universe)
        )

        # Step C: Calculate six-month average cost.
        result = calculate_average_cost(
            result,
            cost_columns,
        )

        # Step D: Validate all results.
        validate_output(
            result,
            current_universe,
            cost_columns,
        )

        # Step E: Sort and save.
        result = result.sort_values(
            "SYMBOL"
        ).reset_index(drop=True)

        FEATURES_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        result.to_csv(
            OUTPUT_FILE,
            index=False,
        )

        # ----------------------------------------------------
        # DISPLAY RESULTS
        # ----------------------------------------------------

        print("\nHISTORICAL MONTH STATUS:")

        for column in status_columns:

            print(f"\n{column}")

            print(
                result[column]
                .value_counts()
                .to_string()
            )

        print("\nAVERAGE COST STATUS:")

        print(
            result["AVG_COST_STATUS"]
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

        print("\nSAMPLE RESULTS:")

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
            *cost_columns,
            "VALID_MONTH_COUNT",
            "AVG_COST_AVAILABLE",
            "AVG_COST_6M",
            "AVG_COST_STATUS",
        ]

        sample = result.loc[
            result["SYMBOL"].isin(sample_symbols),
            display_columns,
        ]

        print(
            sample.to_string(index=False)
        )

        print("\nOUTPUT SAVED:", OUTPUT_FILE)

        print("SOURCE FILES: NOT MODIFIED")

        print("VALIDATION: PASSED")

        return 0

    except Exception as exc:

        print("\n[ERROR]", exc)

        return 1


if __name__ == "__main__":
    sys.exit(main())
