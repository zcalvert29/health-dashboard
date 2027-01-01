"""Check that Garmin's Personal API returns what the dashboard needs.

Reads the key from the GARMIN_API_KEY environment variable. Never prints it.
Only sends read requests.
"""
import json
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from garmin_personal_api import GarminPersonalApiClient, PersonalApiAuthenticator

# Yesterday in Iowa time, the latest full day
DAY = (datetime.now(ZoneInfo("America/Chicago")) - timedelta(days=1)).date().isoformat()


def show(name, expected, call):
    """Run one request and print a trimmed copy of the answer."""
    print(f"\n=== {name} ===")
    print(f"Expected: {expected}")
    try:
        data = call()
    except Exception as exc:  # keep going so every check gets a result
        print(f"FAILED: {type(exc).__name__}: {exc}")
        return None
    if not data:
        print("EMPTY: the request worked but returned nothing")
        return data
    print(json.dumps(data, indent=1, default=str)[:2500])
    return data


def main():
    key = os.environ.get("GARMIN_API_KEY", "").strip()
    if not key:
        sys.exit("GARMIN_API_KEY is not set")

    with PersonalApiAuthenticator() as auth:
        token = auth.obtain_token(key)
    print("Token received")

    with GarminPersonalApiClient(token.access_token) as client:
        show("HRV", "an overnight average",
             lambda: client.get_daily_hrv(DAY))
        show("Sleep", "time asleep, score, start and end times",
             lambda: client.get_daily_sleep(DAY))
        show("Daily summary", "resting heart rate and steps",
             lambda: client.get_daily_summaries(DAY, DAY))
        show("HR zone settings", "max heart rate and zone floors",
             client.get_heart_rate_zones)
        found = show("Activities", "recent activities, including strength",
                     lambda: client.search_activities(limit=100))

        items = found if isinstance(found, list) else []
        lift = next(
            (a for a in items
             if "strength" in str(a.get("activityType", "")).lower()),
            None,
        )
        if lift is None:
            print("\nNo strength activity found, so zone time was not tested")
            return
        # Not one of the client's built-in methods, so this may fail
        show("Zone time for the strength session",
             "seconds in zones 1-5",
             lambda: client.get(
                 f"/activity-service/activity/{lift['activityId']}/hrTimeInZones"))


if __name__ == "__main__":
    main()
