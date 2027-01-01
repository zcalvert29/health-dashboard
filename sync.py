"""Pull Garmin data through the Personal API into data/*.csv.

The first run backfills BACKFILL_DAYS. Later runs refresh recent days and fill gaps.
Reads the key from GARMIN_API_KEY. Only sends read requests.
"""
import csv
import json
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from garmin_personal_api import (GarminPersonalApiClient, HttpError,
                                 PersonalApiAuthenticator)

TZ = ZoneInfo("America/Chicago")
DATA = Path(__file__).parent / "data"
BACKFILL_DAYS = 180   # enough for a 60-day baseline behind a 90-day chart
REFRESH_DAYS = 7      # late watch syncs can change recent days
DAILY_COLS = ["date", "steps", "active_calories", "sleep_hours", "sleep_score",
              "resting_hr", "hrv", "bed_hours", "bed_at", "wake_at"]
ACTIVITY_COLS = ["id", "date", "activity", "minutes", "miles", "avg_hr",
                 "calories", "zone23_min", "zone45_min"]
NAMES = {"walking": "Walking", "running": "Running", "treadmill_running": "Treadmill run",
         "strength_training": "Strength", "yoga": "Yoga", "indoor_cycling": "Indoor cycling",
         "indoor_rowing": "Indoor rowing"}


def request(call):
    """Run a request. Retry timeouts and rate limits; treat 'not found' as no data."""
    for attempt in range(5):
        try:
            time.sleep(0.2)
            return call()
        except HttpError as exc:
            text = str(exc)
            if "HTTP 404" in text:
                return None
            busy = any(f"HTTP {c}" in text for c in (429, 500, 502, 503, 504))
            if not busy or attempt == 4:
                # keep the error short: gateway errors return whole web pages
                raise SystemExit(f"Garmin request failed: {text[:200]}")
            time.sleep(20 * (attempt + 1))


def read_rows(name):
    path = DATA / name
    if not path.exists():
        return []
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_rows(name, cols, rows):
    with (DATA / name).open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=cols)
        writer.writeheader()
        writer.writerows(rows)


def hours_from_midnight(ms, day):
    """Clock time as hours from midnight of the wake-up date (negative = evening before)."""
    if not ms:
        return None
    local = datetime.fromtimestamp(ms / 1000, TZ).replace(tzinfo=None)
    return round((local - datetime.fromisoformat(day)).total_seconds() / 3600, 2)


def night(client, day):
    row = {}
    sleep = request(lambda: client.get_daily_sleep(day)) or {}
    asleep = sleep.get("sleepTimeSeconds")
    if asleep:
        awake = sleep.get("awakeSleepSeconds") or 0
        row["sleep_hours"] = round(asleep / 3600, 2)
        row["bed_hours"] = round((asleep + awake) / 3600, 2)
        row["sleep_score"] = ((sleep.get("sleepScores") or {}).get("overall") or {}).get("value")
        row["bed_at"] = hours_from_midnight(sleep.get("sleepStartTimestampGMT"), day)
        row["wake_at"] = hours_from_midnight(sleep.get("sleepEndTimestampGMT"), day)
    hrv = request(lambda: client.get_daily_hrv(day)) or {}
    row["hrv"] = (hrv.get("hrvSummary") or {}).get("lastNightAvg")
    return row


def summaries(client, days):
    """Steps, active calories and resting heart rate, fetched in four-week blocks."""
    out = {}
    first, last = date.fromisoformat(min(days)), date.fromisoformat(max(days))
    while first <= last:
        end = min(first + timedelta(days=27), last)
        reply = request(lambda: client.get_daily_summaries(first.isoformat(), end.isoformat())) or {}
        for item in reply.get("data", []):
            out[item["calendarDate"]] = {
                "steps": ((item.get("movement") or {}).get("steps") or {}).get("value"),
                "active_calories": (item.get("calories") or {}).get("burnedActive"),
                "resting_hr": (item.get("heartRate") or {}).get("restingValue"),
            }
        first = end + timedelta(days=1)
    return out


def activity_row(item):
    key = item["activityType"]["typeKey"]
    name = NAMES.get(key, key.replace("_v2", "").replace("_", " ").capitalize())
    zones = [item.get(f"hrTimeInZone_{i}") or 0 for i in range(1, 6)]
    on_foot = "walk" in key or "running" in key
    meters = item.get("distance")
    return {
        "id": item["activityId"],
        "date": item["startTimeLocal"][:10],
        "activity": name,
        "minutes": round((item.get("duration") or 0) / 60, 1),
        "miles": round(meters / 1609.344, 2) if on_foot and meters else None,
        "avg_hr": int(item["averageHR"]) if item.get("averageHR") else None,
        "calories": int(item["calories"]) if item.get("calories") else None,
        "zone23_min": round((zones[1] + zones[2]) / 60, 1),
        "zone45_min": round((zones[3] + zones[4]) / 60, 1),
    }


def activities(client, since):
    rows, start = [], 0
    while True:
        page = request(lambda: client.search_activities(start=start, limit=100)) or []
        rows += [activity_row(a) for a in page if a["startTimeLocal"][:10] >= since]
        if len(page) < 100 or page[-1]["startTimeLocal"][:10] < since:
            return sorted(rows, key=lambda r: (r["date"], r["id"]), reverse=True)
        start += 100


def main():
    key = os.environ.get("GARMIN_API_KEY", "").strip()
    if not key:
        sys.exit("GARMIN_API_KEY is not set")
    DATA.mkdir(exist_ok=True)
    today = datetime.now(TZ).date()
    window = [(today - timedelta(days=i)).isoformat() for i in range(BACKFILL_DAYS)][::-1]

    have = {r["date"]: r for r in read_rows("daily.csv")}
    wanted = [d for d in window if d not in have or d >= window[-REFRESH_DAYS]]

    with PersonalApiAuthenticator() as auth:
        token = request(lambda: auth.obtain_token(key))
    if token is None:
        sys.exit("Garmin did not return a token")

    with GarminPersonalApiClient(token.access_token) as client:
        totals = summaries(client, wanted)
        for number, day in enumerate(wanted, 1):
            row = {"date": day, **totals.get(day, {}), **night(client, day)}
            if day == today.isoformat():  # the day isn't over, so totals would mislead
                row.pop("steps", None)
                row.pop("active_calories", None)
            have[day] = row
            if number % 30 == 0:
                print(f"{number} of {len(wanted)} days")
        older = [r for r in read_rows("activities.csv") if r["date"] < window[0]]
        recent = activities(client, window[0])

    # Never replace good data with an empty reply
    if not totals or not any(r.get("hrv") for r in have.values()):
        sys.exit("Garmin returned no daily data, so nothing was saved")
    write_rows("daily.csv", DAILY_COLS, [have[d] for d in sorted(have)])
    write_rows("activities.csv", ACTIVITY_COLS, recent + older)
    (DATA / "meta.json").write_text(json.dumps(
        {"synced_at": datetime.now(TZ).isoformat(timespec="minutes")}))
    print(f"Saved {len(have)} days and {len(recent) + len(older)} activities")


if __name__ == "__main__":
    main()
