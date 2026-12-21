
from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd


# ============================================================
# ROLLOVERFORGE | SPOT FEATURES
#
# Production feature:
#   SPOT
#   PREVIOUS_SPOT
#   M_O_M_PCT
#
# Security identity:
#   ISIN is primary.
#   Symbol is secondary.
#
# Universe:
#   Actual current FUTSTK symbols.
#
# Source data is read-only.
# Existing output is never overwritten.
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_ROOT = PROJECT_ROOT / "data" / "November_sheet_data"
SELECTION = DATA_ROOT / "04_SELECTION"

CM_CURRENT = (
    SELECTION / "CM_latest_month_stock"
    / "cm_equity_latest_20261123.csv"
)

CM_PREVIOUS = (
    SELECTION / "CM_previous_month_stock"
    / "cm_equity_previous_20261027.csv"
)

FO_CURRENT = (
    SELECTION / "FO_latest_month"
    / "fo_futures_latest_20261123.csv"
)

OUTPUT_DIR = DATA_ROOT / "05_ROLLOVER_FEATURES"
OUTPUT_FILE = OUTPUT_DIR / "spot_M_o_M_20261123.csv"


def normalize(series: pd.Series) -> pd.Series:
    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace({"": pd.NA, "NAN": pd.NA, "NONE": pd.NA})
    )


def load_cash_file(path: Path) -> tuple[pd.DataFrame, pd.Timestamp]:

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
        pd.to_datetime(df["TradDt"], errors="coerce")
        .dropna()
        .dt.normalize()
        .unique()
    )

    if len(dates) != 1:
        raise ValueError(
            f"{path.name}: expected one trade date; found {len(dates)}"
        )

    df = df.loc[
        df["SERIES_KEY"].eq("EQ")
    ].copy()

    if df["SYMBOL_KEY"].isna().any():
        raise ValueError(
            f"{path.name}: blank EQ symbols found."
        )

    return df, pd.Timestamp(dates[0])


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

    unique_symbols = sorted(futstk.unique().tolist())

    return unique_symbols, trade_date


def build_spot_features() -> pd.DataFrame:

    current, current_date = load_cash_file(CM_CURRENT)
    previous, previous_date = load_cash_file(CM_PREVIOUS)

    futures_symbols, futures_date = load_current_futures_symbols(
        FO_CURRENT
    )

    if current_date != futures_date:
        raise ValueError(
            "Current CM and FO trade dates do not match."
        )

    if current_date <= previous_date:
        raise ValueError(
            "Current CM date must be after previous CM date."
        )

    # --------------------------------------------------------
    # Duplicate identity checks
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

    # Lookup tables retain only unambiguous unique records.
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
    # Process actual FUTSTK universe
    # --------------------------------------------------------

    for symbol in futures_symbols:

        record = {
            "TRADE_DATE": current_date.strftime("%Y-%m-%d"),
            "PREVIOUS_TRADE_DATE": previous_date.strftime("%Y-%m-%d"),
            "SYMBOL": symbol,
            "ISIN": None,
            "SPOT": None,
            "PREVIOUS_SYMBOL": None,
            "PREVIOUS_ISIN": None,
            "PREVIOUS_SPOT": None,
            "M_O_M_PCT": None,
            "IDENTITY_STATUS": None,
            "CALC_STATUS": None,
        }

        if current_symbol_counts.get(symbol, 0) != 1:
            record["IDENTITY_STATUS"] = "DUPLICATE_CURRENT_SYMBOL"
            record["CALC_STATUS"] = "INVALID"
            output_rows.append(record)
            continue

        current_row = current_by_symbol[symbol]

        isin = current_row["ISIN_KEY"]
        spot = current_row["SPOT_PRICE"]

        record["ISIN"] = isin
        record["SPOT"] = spot

        if pd.isna(spot) or spot <= 0:
            record["IDENTITY_STATUS"] = "INVALID_CURRENT_SPOT"
            record["CALC_STATUS"] = "INVALID"
            output_rows.append(record)
            continue

        if pd.isna(isin):
            record["IDENTITY_STATUS"] = "CURRENT_ISIN_MISSING"
            record["CALC_STATUS"] = "NOT_AVAILABLE"
            output_rows.append(record)
            continue

        if current_isin_counts.get(isin, 0) > 1:
            record["IDENTITY_STATUS"] = "DUPLICATE_CURRENT_ISIN"
            record["CALC_STATUS"] = "INVALID"
            output_rows.append(record)
            continue

        # ----------------------------------------------------
        # Primary matching: ISIN
        # ----------------------------------------------------

        previous_isin_count = previous_isin_counts.get(isin, 0)

        if previous_isin_count > 1:
            record["IDENTITY_STATUS"] = "DUPLICATE_PREVIOUS_ISIN"
            record["CALC_STATUS"] = "INVALID"
            output_rows.append(record)
            continue

        if previous_isin_count == 1:

            old = previous_by_isin[isin]

            previous_symbol = old["SYMBOL_KEY"]
            previous_spot = old["SPOT_PRICE"]

            record["PREVIOUS_SYMBOL"] = previous_symbol
            record["PREVIOUS_ISIN"] = old["ISIN_KEY"]
            record["PREVIOUS_SPOT"] = previous_spot

            if previous_symbol == symbol:
                record["IDENTITY_STATUS"] = "SAME_SYMBOL_SAME_ISIN"
            else:
                record["IDENTITY_STATUS"] = "SYMBOL_CHANGED_SAME_ISIN"

            if pd.isna(previous_spot) or previous_spot <= 0:
                record["CALC_STATUS"] = "INVALID_PREVIOUS_SPOT"
            else:
                record["M_O_M_PCT"] = (
                    (spot - previous_spot) / previous_spot
                ) * 100

                record["CALC_STATUS"] = "VALID"

        else:

            # ------------------------------------------------
            # Secondary diagnostic: same symbol, different ISIN
            # ------------------------------------------------

            previous_symbol_count = previous_symbol_counts.get(
                symbol, 0
            )

            if previous_symbol_count > 1:
                record["IDENTITY_STATUS"] = "DUPLICATE_PREVIOUS_SYMBOL"
                record["CALC_STATUS"] = "INVALID"

            elif previous_symbol_count == 1:

                old = previous_by_symbol[symbol]

                record["IDENTITY_STATUS"] = (
                    "SAME_SYMBOL_DIFFERENT_ISIN"
                )

                record["PREVIOUS_SYMBOL"] = old["SYMBOL_KEY"]
                record["PREVIOUS_ISIN"] = old["ISIN_KEY"]

                # Do not treat different ISIN price as previous
                # price for the current security.
                record["PREVIOUS_SPOT"] = None
                record["CALC_STATUS"] = "IDENTITY_MISMATCH"

            else:
                record["IDENTITY_STATUS"] = "NO_PREVIOUS_IDENTITY"
                record["CALC_STATUS"] = "NO_HISTORY"

        output_rows.append(record)

    result = pd.DataFrame(output_rows)

    return result


def validate_output(result: pd.DataFrame) -> None:

    if result.empty:
        raise ValueError("No spot feature records were produced.")

    if result["SYMBOL"].duplicated().any():
        raise ValueError("Duplicate output symbols found.")

    valid = result["CALC_STATUS"].eq("VALID")

    if result.loc[valid, "M_O_M_PCT"].isna().any():
        raise ValueError("Valid M_O_M records contain missing values.")

    if result.loc[~valid, "M_O_M_PCT"].notna().any():
        raise ValueError(
            "Non-valid identity records contain M_O_M values."
        )

    if result.loc[valid, "PREVIOUS_SPOT"].le(0).any():
        raise ValueError("Non-positive previous spot in valid records.")

    if not result.loc[valid, "M_O_M_PCT"].notna().all():
        raise ValueError("M_O_M validation failed.")


def main() -> int:

    print("=" * 72)
    print("ROLLOVERFORGE | SPOT FEATURES")
    print("=" * 72)

    try:

        if OUTPUT_FILE.exists():
            raise FileExistsError(
                f"Output already exists. Will not overwrite: {OUTPUT_FILE}"
            )

        result = build_spot_features()

        validate_output(result)

        OUTPUT_DIR.mkdir(
            parents=True,
            exist_ok=True,
        )

        result.to_csv(
            OUTPUT_FILE,
            index=False,
        )

        print(f"\nTrade date: {result['TRADE_DATE'].iloc[0]}")
        print(f"Previous date: {result['PREVIOUS_TRADE_DATE'].iloc[0]}")
        print(f"FUTSTK symbols processed: {len(result)}")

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

        print("\nSAMPLE FEATURES:")
        print(
            result[
                [
                    "SYMBOL",
                    "ISIN",
                    "SPOT",
                    "PREVIOUS_SPOT",
                    "M_O_M_PCT",
                    "IDENTITY_STATUS",
                    "CALC_STATUS",
                ]
            ]
            .head(10)
            .to_string(index=False)
        )

        print(f"\nOUTPUT SAVED: {OUTPUT_FILE}")
        print("SOURCE CSV FILES: NOT MODIFIED")
        print("VALIDATION: PASSED")

        return 0

    except Exception as exc:

        print(f"\n[ERROR] {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
