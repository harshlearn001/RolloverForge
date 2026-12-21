
from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd


# ============================================================
# ROLLOVERFORGE | REAL NSE INPUT AUDIT
# Actual selected market data only.
# Read-only. No calculations or source modifications.
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

SELECTION = (
    PROJECT_ROOT
    / "data"
    / "November_sheet_data"
    / "04_SELECTION"
)

REPORT_DIR = SELECTION / "reports"
REPORT_FILE = REPORT_DIR / "01_real_input_audit.txt"

CM_LATEST = (
    SELECTION / "CM_latest_month_stock"
    / "cm_equity_latest_20261123.csv"
)

CM_PREVIOUS = (
    SELECTION / "CM_previous_month_stock"
    / "cm_equity_previous_20261027.csv"
)

FO_LATEST = (
    SELECTION / "FO_latest_month"
    / "fo_futures_latest_20261123.csv"
)

FO_HISTORY = SELECTION / "FO_last_six_month"

CM_COLUMNS = {
    "TradDt", "TckrSymb", "SctySrs", "ClsPric"
}

FO_COLUMNS = {
    "INSTRUMENT", "SYMBOL", "EXP_DATE",
    "CLOSE_PRICE", "OPEN_INT*", "TRD_QTY"
}


class AuditError(Exception):
    pass


def symbol_set(series: pd.Series) -> set[str]:
    return set(
        series.dropna()
        .astype("string")
        .str.strip()
        .str.upper()
        .loc[lambda x: x.ne("")]
        .tolist()
    )


def load_csv(path: Path, required: set[str]) -> pd.DataFrame:

    if not path.is_file():
        raise AuditError(f"Input file missing: {path}")

    df = pd.read_csv(path, low_memory=False)

    missing = required - set(df.columns)

    if missing:
        raise AuditError(
            f"{path.name}: missing columns {sorted(missing)}"
        )

    return df


def inspect_cash(path: Path) -> dict:

    df = load_csv(path, CM_COLUMNS)

    symbols = (
        df["TckrSymb"].astype("string")
        .str.strip().str.upper()
    )

    series = (
        df["SctySrs"].astype("string")
        .str.strip().str.upper()
    )

    price = pd.to_numeric(df["ClsPric"], errors="coerce")

    dates = (
        pd.to_datetime(df["TradDt"], errors="coerce")
        .dropna()
        .dt.strftime("%Y-%m-%d")
        .unique()
        .tolist()
    )

    eq = df.loc[series.eq("EQ")].copy()
    eq_symbols = symbol_set(eq["TckrSymb"])

    duplicate_symbols = int(
        eq.assign(_symbol=symbols[series.eq("EQ")])
        ["_symbol"].duplicated().sum()
    )

    return {
        "file": path.name,
        "rows": len(df),
        "eq_rows": len(eq),
        "symbols": eq_symbols,
        "dates": dates,
        "invalid_prices": int(
            (price.isna() | price.le(0)).sum()
        ),
        "duplicate_eq_symbols": duplicate_symbols,
    }


def trade_date_from_filename(path: Path) -> pd.Timestamp:

    match = re.search(r"(20\d{6})", path.name)

    if not match:
        raise AuditError(
            f"Cannot extract trade date: {path.name}"
        )

    return pd.to_datetime(
        match.group(1),
        format="%Y%m%d"
    )


def inspect_futures(path: Path) -> dict:

    df = load_csv(path, FO_COLUMNS)

    trade_date = trade_date_from_filename(path)

    df["_instrument"] = (
        df["INSTRUMENT"].astype("string")
        .str.strip().str.upper()
    )

    df["_symbol"] = (
        df["SYMBOL"].astype("string")
        .str.strip().str.upper()
    )

    df["_expiry"] = pd.to_datetime(
        df["EXP_DATE"], errors="coerce"
    )

    df["_close"] = pd.to_numeric(
        df["CLOSE_PRICE"], errors="coerce"
    )

    df["_oi"] = pd.to_numeric(
        df["OPEN_INT*"], errors="coerce"
    )

    df["_trd_qty"] = pd.to_numeric(
        df["TRD_QTY"], errors="coerce"
    )

    duplicate_keys = int(
        df.duplicated(
            ["_instrument", "_symbol", "_expiry"]
        ).sum()
    )

    futstk = df[
        df["_instrument"].eq("FUTSTK")
    ].copy()

    eligible = futstk[
        futstk["_expiry"].notna()
        & (futstk["_expiry"] >= trade_date)
    ].copy()

    expiry_count = (
        eligible.groupby("_symbol")["_expiry"]
        .nunique()
    )

    two_expiry_symbols = set(
        expiry_count[expiry_count >= 2].index
    )

    invalid_oi = int(
        eligible["_oi"].isna().sum()
        + eligible["_oi"].lt(0).sum()
    )

    invalid_close = int(
        eligible["_close"].isna().sum()
        + eligible["_close"].le(0).sum()
    )

    return {
        "file": path.name,
        "trade_date": trade_date,
        "rows": len(df),
        "futstk_rows": len(futstk),
        "futidx_rows": int(
            df["_instrument"].eq("FUTIDX").sum()
        ),
        "symbols": symbol_set(futstk["_symbol"]),
        "two_expiry_symbols": two_expiry_symbols,
        "eligible_rows": len(eligible),
        "unique_expiries": int(
            eligible["_expiry"].nunique()
        ),
        "duplicate_keys": duplicate_keys,
        "invalid_oi": invalid_oi,
        "invalid_close": invalid_close,
    }


def main() -> int:

    lines = []
    errors = []
    warnings = []

    def log(message=""):
        print(message)
        lines.append(str(message))

    log("=" * 72)
    log("ROLLOVERFORGE | REAL NSE INPUT AUDIT")
    log("=" * 72)
    log("MODE: READ-ONLY")

    try:

        # ----------------------------------------------------
        # CASH MARKET
        # ----------------------------------------------------

        log("\n========== CASH MARKET ==========")

        current_cm = inspect_cash(CM_LATEST)
        previous_cm = inspect_cash(CM_PREVIOUS)

        for item in (current_cm, previous_cm):

            log(f"\nFile: {item['file']}")
            log(f"Rows: {item['rows']:,}")
            log(f"EQ rows: {item['eq_rows']:,}")
            log(f"Unique EQ symbols: {len(item['symbols'])}")
            log(f"Trade dates: {item['dates']}")
            log(f"Invalid close prices: {item['invalid_prices']}")
            log(
                "Duplicate EQ symbols: "
                f"{item['duplicate_eq_symbols']}"
            )

            if item["invalid_prices"]:
                warnings.append(
                    f"{item['file']}: invalid prices."
                )

            if item["duplicate_eq_symbols"]:
                warnings.append(
                    f"{item['file']}: duplicate EQ symbols."
                )

        common_spot = (
            current_cm["symbols"]
            & previous_cm["symbols"]
        )

        log(
            f"\nCommon current/previous EQ symbols: "
            f"{len(common_spot)}"
        )

        log(
            f"New current-month EQ symbols: "
            f"{len(current_cm['symbols'] - previous_cm['symbols'])}"
        )

        log(
            f"Missing from current-month EQ: "
            f"{len(previous_cm['symbols'] - current_cm['symbols'])}"
        )

        # ----------------------------------------------------
        # FUTURES SNAPSHOTS
        # ----------------------------------------------------

        log("\n========== LATEST FUTURES ==========")

        current_fo = inspect_futures(FO_LATEST)

        history_files = sorted(FO_HISTORY.glob("*.csv"))

        log(
            f"Historical futures files found: "
            f"{len(history_files)}"
        )

        if len(history_files) != 6:
            warnings.append(
                f"Expected six historical futures files; "
                f"found {len(history_files)}."
            )

        historical_results = []

        for path in history_files:

            item = inspect_futures(path)
            historical_results.append(item)

        for item in [current_fo] + historical_results:

            log(f"\nFile: {item['file']}")
            log(f"Trade date: {item['trade_date'].date()}")
            log(f"Total rows: {item['rows']:,}")
            log(f"FUTSTK rows: {item['futstk_rows']:,}")
            log(f"FUTIDX rows: {item['futidx_rows']:,}")
            log(
                "Eligible futures rows: "
                f"{item['eligible_rows']:,}"
            )
            log(
                "Symbols with at least two eligible expiries: "
                f"{len(item['two_expiry_symbols'])}"
            )
            log(
                f"Duplicate contract keys: "
                f"{item['duplicate_keys']}"
            )
            log(f"Invalid eligible OI: {item['invalid_oi']}")
            log(
                f"Invalid eligible close: "
                f"{item['invalid_close']}"
            )

            if item["duplicate_keys"]:
                warnings.append(
                    f"{item['file']}: duplicate contract keys."
                )

            if item["invalid_oi"] or item["invalid_close"]:
                warnings.append(
                    f"{item['file']}: invalid futures values."
                )

        # ----------------------------------------------------
        # SPOT / FUTURES MATCHING
        # ----------------------------------------------------

        log("\n========== SYMBOL MATCHING ==========")

        matched = (
            current_cm["symbols"]
            & current_fo["symbols"]
        )

        matched_two = (
            current_cm["symbols"]
            & current_fo["two_expiry_symbols"]
        )

        log(f"Current EQ symbols: {len(current_cm['symbols'])}")
        log(f"Latest FUTSTK symbols: {len(current_fo['symbols'])}")
        log(f"Matched EQ/FUTSTK symbols: {len(matched)}")
        log(f"Matched symbols with two expiries: {len(matched_two)}")

        log("\nFirst 25 matched symbols:")
        for symbol in sorted(matched_two)[:25]:
            log(f"  {symbol}")

        # ----------------------------------------------------
        # DATE IDENTITY
        # ----------------------------------------------------

        log("\n========== DATE IDENTITY ==========")

        log(f"Current CM date(s): {current_cm['dates']}")
        log(
            "Latest FO date: "
            f"{current_fo['trade_date'].date()}"
        )

        log(f"Previous CM date(s): {previous_cm['dates']}")

        if (
            len(current_cm["dates"]) != 1
            or current_cm["dates"][0]
            != current_fo["trade_date"].strftime("%Y-%m-%d")
        ):
            warnings.append(
                "Latest CM and FO trade dates do not match."
            )

        # Find previous futures snapshot
        previous_date = pd.to_datetime(
            previous_cm["dates"][0]
        )

        previous_fo = next(
            (
                item for item in historical_results
                if item["trade_date"] == previous_date
            ),
            None,
        )

        if previous_fo is None:
            warnings.append(
                "No historical FO snapshot matches previous CM date."
            )
        else:
            previous_matches = (
                previous_cm["symbols"]
                & previous_fo["symbols"]
            )

            log(
                "Previous CM / FO matched symbols: "
                f"{len(previous_matches)}"
            )

        # ----------------------------------------------------
        # SUMMARY
        # ----------------------------------------------------

    except Exception as exc:
        errors.append(str(exc))

    log("\n========== AUDIT SUMMARY ==========")
    log(f"Errors: {len(errors)}")
    log(f"Warnings: {len(warnings)}")

    for warning in warnings:
        log(f"[WARNING] {warning}")

    for error in errors:
        log(f"[ERROR] {error}")

    if errors:
        log("STATUS: FAILED")
    elif warnings:
        log("STATUS: REVIEW WARNINGS")
    else:
        log("STATUS: INPUT AUDIT PASSED")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    REPORT_FILE.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )

    print(f"\nREPORT SAVED: {REPORT_FILE}")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
