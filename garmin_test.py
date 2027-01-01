"""Find where heart rate zone time can come from in Garmin's Personal API.

Reads the key from GARMIN_API_KEY. Never prints it. Only sends read requests.
"""
import io
import os
import sys
import time
import zipfile

import fitdecode
from garmin_personal_api import (GarminPersonalApiClient, HttpError,
                                 PersonalApiAuthenticator)

MAX_GAP = 30  # seconds; longer gaps between samples are treated as pauses


def retry(call, tries=4):
    """Garmin sometimes times out, so wait and try again."""
    for attempt in range(tries):
        try:
            return call()
        except HttpError as exc:
            if attempt == tries - 1 or not any(c in str(exc) for c in ("HTTP 502", "HTTP 503", "HTTP 504")):
                raise
            time.sleep(15 * (attempt + 1))


def zone_fields(obj, path=""):
    """Every field with 'zone' in its name, however deeply nested."""
    found = {}
    if isinstance(obj, dict):
        for key, value in obj.items():
            here = f"{path}.{key}" if path else key
            if "zone" in key.lower() and not isinstance(value, (dict, list)):
                found[here] = value
            found.update(zone_fields(value, here))
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            found.update(zone_fields(value, f"{path}[{i}]"))
    return found


def from_fit(blob, floors):
    """Seconds in zones 1-5, worked out from the recorded heart rate samples."""
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        name = next(n for n in archive.namelist() if n.lower().endswith(".fit"))
        data = archive.read(name)
    samples = []
    with fitdecode.FitReader(io.BytesIO(data)) as fit:
        for frame in fit:
            if isinstance(frame, fitdecode.FitDataMessage) and frame.name == "record":
                hr = frame.get_value("heart_rate", fallback=None)
                stamp = frame.get_value("timestamp", fallback=None)
                if stamp is not None:
                    samples.append((stamp, hr))
    seconds = [0.0] * 5
    for (start, hr), (end, _) in zip(samples, samples[1:]):
        gap = (end - start).total_seconds()
        if hr is None or gap > MAX_GAP:
            continue
        zone = sum(hr >= floor for floor in floors)
        if zone:
            seconds[zone - 1] += gap
    return [round(s) for s in seconds]


def main():
    key = os.environ.get("GARMIN_API_KEY", "").strip()
    if not key:
        sys.exit("GARMIN_API_KEY is not set")

    with PersonalApiAuthenticator() as auth:
        token = retry(lambda: auth.obtain_token(key))

    with GarminPersonalApiClient(token.access_token) as client:
        zones = retry(client.get_heart_rate_zones)
        default = next(z for z in zones if z["sport"] == "DEFAULT")
        floors = [default[f"zone{i}Floor"] for i in range(1, 6)]

        items = retry(lambda: client.search_activities(limit=100))
        lift = next(a for a in items
                    if "strength" in a["activityType"]["typeKey"])
        print("Testing the strength session from", lift["startTimeLocal"])

        print("In the activity list:", zone_fields(lift) or "no zone fields")
        detail = retry(lambda: client.get_activity(lift["activityId"]))
        print("In the activity detail:", zone_fields(detail) or "no zone fields")

        blob = retry(lambda: client.download_activity(lift["activityId"]))
        print("Worked out from the activity file:", from_fit(blob, floors))


if __name__ == "__main__":
    main()
