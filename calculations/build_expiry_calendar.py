
from datetime import date, timedelta
from calendar import monthrange
from pathlib import Path
import csv

PROJECT_ROOT = Path(__file__).resolve().parents[1]

OUTPUT_DIR = PROJECT_ROOT / "reference"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "expiry_calendar.csv"

# Official NSE equity-market holidays for 2026.
# Update this reference list when adding another year.
NSE_HOLIDAYS = {
    date(2026, 1, 15),
    date(2026, 1, 26),
    date(2026, 3, 3),
    date(2026, 3, 26),
    date(2026, 3, 31),
    date(2026, 4, 3),
    date(2026, 4, 14),
    date(2026, 5, 1),
    date(2026, 5, 28),
    date(2026, 6, 26),
    date(2026, 9, 14),
    date(2026, 10, 2),
    date(2026, 10, 20),
    date(2026, 11, 10),
    date(2026, 11, 24),
    date(2026, 12, 25),
}


def is_trading_day(day):
    return day.weekday() < 5 and day not in NSE_HOLIDAYS


def last_tuesday(year, month):
    last_day = date(year, month, monthrange(year, month)[1])
    days_back = (last_day.weekday() - 1) % 7
    return last_day - timedelta(days=days_back)


def actual_expiry(year, month):
    day = last_tuesday(year, month)

    while not is_trading_day(day):
        day -= timedelta(days=1)

    return day


def previous_trading_sessions(expiry, count=5):
    sessions = []
    day = expiry - timedelta(days=1)

    while len(sessions) < count:
        if is_trading_day(day):
            sessions.append(day)

        day -= timedelta(days=1)

    return list(reversed(sessions))


def build_calendar(start_year, start_month, end_year, end_month):
    rows = []

    year, month = start_year, start_month

    while (year, month) <= (end_year, end_month):
        scheduled = last_tuesday(year, month)
        expiry = actual_expiry(year, month)

        tracking_dates = previous_trading_sessions(expiry)

        rows.append({
            "MONTH": f"{year}-{month:02d}",
            "SCHEDULED_LAST_TUESDAY": scheduled.isoformat(),
            "ACTUAL_EXPIRY_DATE": expiry.isoformat(),
            "TRACKING_DATE_1": tracking_dates[0].isoformat(),
            "TRACKING_DATE_2": tracking_dates[1].isoformat(),
            "TRACKING_DATE_3": tracking_dates[2].isoformat(),
            "TRACKING_DATE_4": tracking_dates[3].isoformat(),
            "TRACKING_DATE_5": tracking_dates[4].isoformat(),
            "STATUS": (
                "HOLIDAY_ADJUSTED"
                if scheduled != expiry else "NORMAL"
            ),
        })

        if month == 12:
            year += 1
            month = 1
        else:
            month += 1

    return rows


if __name__ == "__main__":
    # Historical window: June to December 2026
    rows = build_calendar(2026, 6, 2026, 12)

    with OUTPUT_FILE.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nExpiry calendar created: {OUTPUT_FILE}")
    print(f"Total monthly expiries: {len(rows)}")

    for row in rows:
        print(
            row["MONTH"],
            "| Expiry:", row["ACTUAL_EXPIRY_DATE"],
            "| Tracking:", row["TRACKING_DATE_1"],
            "to", row["TRACKING_DATE_5"],
            "|", row["STATUS"],
        )
