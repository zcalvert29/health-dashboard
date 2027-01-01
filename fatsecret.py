"""FatSecret diary access (OAuth 1.0). Standard library only.

Run `python fatsecret.py` once on your own computer to authorize the app.
It prints the block to paste into Streamlit secrets. Nothing is saved to disk.
"""
import base64
import getpass
import hashlib
import hmac
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

API = "https://platform.fatsecret.com/rest/server.api"
AUTH = "https://authentication.fatsecret.com/oauth/"
EPOCH = date(1970, 1, 1)


def _enc(value):
    return urllib.parse.quote(str(value), safe="~")


def signed(method, url, params, consumer_key, consumer_secret, token="", token_secret=""):
    """The request parameters plus the OAuth fields and signature."""
    p = {**params, "oauth_consumer_key": consumer_key, "oauth_nonce": secrets.token_hex(16),
         "oauth_signature_method": "HMAC-SHA1", "oauth_timestamp": str(int(time.time())),
         "oauth_version": "1.0"}
    if token:
        p["oauth_token"] = token
    pairs = "&".join(f"{k}={v}" for k, v in sorted((_enc(k), _enc(v)) for k, v in p.items()))
    base = "&".join([method, _enc(url), _enc(pairs)])
    key = f"{_enc(consumer_secret)}&{_enc(token_secret)}".encode()
    p["oauth_signature"] = base64.b64encode(hmac.new(key, base.encode(), hashlib.sha1).digest()).decode()
    return p


def _send(method, url, params):
    query = urllib.parse.urlencode(params)
    request = (urllib.request.Request(url, data=query.encode(), method="POST") if method == "POST"
               else urllib.request.Request(f"{url}?{query}"))
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read().decode()
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"FatSecret returned {error.code}: {error.read().decode()[:200]}") from None


def call(creds, method_name, day=None):
    params = {"method": method_name, "format": "json"}
    if day:
        params["date"] = str((day - EPOCH).days)
    full = signed("GET", API, params, creds["consumer_key"], creds["consumer_secret"],
                  creds["token"], creds["token_secret"])
    result = json.loads(_send("GET", API, full))
    if "error" in result:
        raise RuntimeError(f"FatSecret: {result['error'].get('message', 'unknown error')}")
    return result


def month_days(result):
    """The logged days in a *.get_month response (FatSecret sends one day as a dict)."""
    days = (result.get("month") or {}).get("day") or []
    return [days] if isinstance(days, dict) else days


def history(creds, today, days=90):
    """Daily calories and macros, and weigh-ins, for the last `days` days."""
    start = today - timedelta(days=days - 1)
    months = []
    month = start.replace(day=1)
    while month <= today:
        months.append(month)
        month = (month + timedelta(days=32)).replace(day=1)

    food, weight = {}, {}
    for month in months:
        for row in month_days(call(creds, "food_entries.get_month.v2", month)):
            food[EPOCH + timedelta(days=int(row["date_int"]))] = {
                k: float(row[k]) for k in ("calories", "protein", "carbohydrate", "fat")}
        for row in month_days(call(creds, "weights.get_month.v2", month)):
            weight[EPOCH + timedelta(days=int(row["date_int"]))] = float(row["weight_kg"]) * 2.2046226
    keep = lambda rows: {d: v for d, v in sorted(rows.items()) if start <= d <= today}
    return keep(food), keep(weight)


def goal_weight(creds):
    """Goal weight in pounds from the FatSecret profile, or None."""
    kg = float((call(creds, "profile.get").get("profile") or {}).get("goal_weight_kg") or 0)
    return kg * 2.2046226 if kg else None


def day_meals(creds, day):
    """Calories and protein by meal for one day."""
    entries = (call(creds, "food_entries.get.v2", day).get("food_entries") or {}).get("food_entry") or []
    meals = {}
    for entry in [entries] if isinstance(entries, dict) else entries:
        meal = meals.setdefault(entry["meal"].capitalize(), {"calories": 0.0, "protein": 0.0})
        for name in meal:
            meal[name] += float(entry.get(name) or 0)
    return meals


def meals(creds, days):
    """day_meals for several days. FatSecret takes one day per request."""
    with ThreadPoolExecutor(4) as pool:
        return dict(zip(days, pool.map(lambda day: day_meals(creds, day), days)))


def authorize():
    print("From platform.fatsecret.com, under your OAuth 1.0 credentials. Input is hidden.")
    key = getpass.getpass("Consumer Key: ").strip()
    secret = getpass.getpass("Consumer Secret: ").strip()

    url = AUTH + "request_token"
    reply = dict(urllib.parse.parse_qsl(_send("POST", url, signed("POST", url, {"oauth_callback": "oob"}, key, secret))))
    link = AUTH + "authorize?oauth_token=" + _enc(reply["oauth_token"])
    print("\nSign in with your FatSecret app account and allow access:\n" + link)
    webbrowser.open(link)
    code = input("\nCode shown by FatSecret: ").strip()

    url = AUTH + "access_token"
    params = signed("GET", url, {"oauth_verifier": code}, key, secret,
                    reply["oauth_token"], reply["oauth_token_secret"])
    access = dict(urllib.parse.parse_qsl(_send("GET", url, params)))
    print("\nPaste this at the BOTTOM of your Streamlit secrets. Don't share it.\n")
    print("[fatsecret]")
    for name, value in [("consumer_key", key), ("consumer_secret", secret),
                        ("token", access["oauth_token"]), ("token_secret", access["oauth_token_secret"])]:
        print(f'{name} = "{value}"')


if __name__ == "__main__":
    authorize()
