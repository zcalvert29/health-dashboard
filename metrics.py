"""Calculations behind the dashboard. No Streamlit here."""
import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parent / "data"
TARGETS = {"lift": 3, "z23": 150, "z45": 45, "sleep": 8, "bed": 9,
           "yoga": 2, "walk": 5}  # yoga sessions and days with a walk, per week
YOGA_MIN, WALK_MIN = 30, 15  # shortest session that counts
FOOD_DAYS = 5         # good days that put a week on target for food
INCOMPLETE = 0.6      # days under this share of the calorie target look half logged
FOOD_START = pd.Timestamp("2027-01-01")  # FatSecret history starts here
RANGES = {"30 days": 30, "90 days": 90, "6 mo": 183, "1 yr": 365, "All": None}
CARDIO_MIN = 10       # Zone 2+ minutes that make a cardio day


def load():
    daily = pd.read_csv(DATA / "daily.csv", parse_dates=["date"]).set_index("date")
    daily = daily.asfreq("D")  # one row per calendar day, gaps left blank
    acts = pd.read_csv(DATA / "activities.csv", parse_dates=["date"])
    meta = json.loads((DATA / "meta.json").read_text())
    return daily, acts, pd.Timestamp(meta["synced_at"])


def week_start(day):
    """The Sunday on or before a date."""
    return day - timedelta(days=(day.weekday() + 1) % 7)


def weekly(daily, acts, today, first):
    """One row per week from the one containing `first` through the one containing `today`."""
    rows = []
    start = week_start(first)
    while start <= week_start(today):
        end = start + timedelta(days=6)
        a = acts[(acts.date >= start) & (acts.date <= end)]
        d = daily.loc[start:end]
        cardio = a[a.activity != "Strength"]
        minutes = a.minutes.round()
        rows.append({
            "week": start,
            "lift": int((a.activity == "Strength").sum()),
            "z23": int(round(cardio.zone23_min.sum())),
            "z45": int(round(cardio.zone45_min.sum())),
            "yoga": int(((a.activity == "Yoga") & (minutes >= YOGA_MIN)).sum()),
            "walk": int(a[(a.activity == "Walking") & (minutes >= WALK_MIN)].date.nunique()),
            "sleep": round(d.sleep_hours.mean(), 1),
            "bed": round(d.bed_hours.mean(), 1),
        })
        start += timedelta(days=7)
    return pd.DataFrame(rows)


def range_start(choice, today, first):
    """First day shown for a picker choice, no earlier than the first day of data."""
    days = RANGES[choice]
    return first if days is None else max(first, today - timedelta(days=days - 1))


def step(choice, today, start):
    """How daily measures are grouped: D(aily), W(eekly) or M(onthly) averages."""
    if choice in ("30 days", "90 days"):
        return "D"
    return "M" if choice == "All" and (today - start).days > 366 else "W"


def average(data, by):
    """Averages per week or month, labeled by its first day. "D" leaves the data as it is."""
    if by == "D":
        return data
    return data.groupby(week_start if by == "W" else lambda day: day.replace(day=1)).mean()


def monthly(daily, acts, today, food=None, weight=None):
    """One row per calendar month of Garmin data, indexed by the month's first day.

    Lifting and cardio average the completed weeks that start in the month. Everything else
    averages the month's days. Missing values are NaN.
    """
    first = daily.index[0]
    weeks = weekly(daily, acts, today, first)
    weeks = weeks[(weeks.week >= first) & (weeks.week < week_start(today))]
    by_month = weeks.groupby(weeks.week.map(lambda day: day.replace(day=1)))
    out = pd.DataFrame(index=pd.date_range(first.replace(day=1), today, freq="MS"))
    out["weeks"] = by_month.size()
    out["weeks"] = out.weeks.fillna(0).astype(int)
    for key in ("lift", "z23", "z45", "yoga", "walk"):
        out[key] = by_month[key].mean()
        out[f"{key}_hit"] = by_month[key].agg(lambda v, k=key: (v >= TARGETS[k]).sum())
    for name, col in [("sleep", "sleep_hours"), ("bed", "bed_hours"), ("hrv", "hrv"),
                      ("rhr", "resting_hr"), ("steps", "steps")]:
        out[name] = average(daily[col], "M")
    for name in ("calories", "protein", "full", "pro_hit", "cal_hit", "weight"):
        out[name] = np.nan
    if food is not None and food.full.any():
        full = food[food.full]
        for name in ("calories", "protein"):
            out[name] = average(full[name], "M")
        month = full.index.map(lambda day: day.replace(day=1))
        for name in ("full", "pro_hit", "cal_hit"):
            out[name] = full[name].groupby(month).sum()
    if weight is not None and len(weight):
        out["weight"] = average(weight, "M")
    out["weight_change"] = out.weight.diff()
    return out


def baseline(series):
    """Last 7 days against the 60 before: mean plus or minus half a standard deviation."""
    now, prev = series.iloc[-7:].dropna(), series.iloc[-67:-7].dropna()
    if now.empty or len(prev) < 21:
        return None
    half = prev.std() / 2
    return {"now": now.mean(), "low": prev.mean() - half, "high": prev.mean() + half}


def band(series):
    """Normal range for the 7-day average on each day, from the 60 days before that week."""
    prior = series.shift(7).rolling(60, min_periods=21)
    half = prior.std() / 2
    return prior.mean() - half, prior.mean() + half


def flagged_runs(daily):
    """Runs of nights with HRV low and resting HR high (1 SD of the prior 60 nights)."""
    hrv = daily.hrv.shift(1).rolling(60, min_periods=21)
    rhr = daily.resting_hr.shift(1).rolling(60, min_periods=21)
    off = (daily.hrv < hrv.mean() - hrv.std()) & (daily.resting_hr > rhr.mean() + rhr.std())
    runs, current = [], []
    for day, is_off in off.items():
        if is_off:
            current.append(day)
        else:
            if current:
                runs.append((current[0], current[-1], len(current)))
            current = []
    if current:
        runs.append((current[0], current[-1], len(current)))
    return runs


def usual_bedtime(daily):
    prev = daily.bed_at.iloc[-67:-7].dropna()
    return None if prev.empty else prev.median()


def clock(hours):
    total = round(hours * 60) % 1440
    h, m = divmod(total, 60)
    return f"{h % 12 or 12}:{m:02d} {'am' if h < 12 else 'pm'}"


def food_days(food, today, calories, protein, first):
    """One row per day from `first` through today. Only full days count in scores and averages."""
    days = pd.date_range(first, today)
    d = pd.DataFrame.from_dict(food, orient="index", columns=["calories", "protein", "carbohydrate", "fat"],
                               dtype=float)
    d.index = pd.to_datetime(d.index)
    d = d.reindex(days)
    d["logged"] = d.calories > 0
    d["incomplete"] = d.logged & (d.index < today) & (d.calories < INCOMPLETE * (calories or 0))
    d["full"] = d.logged & (d.index < today) & ~d.incomplete
    d["cal_hit"] = d.full & (d.calories <= (calories or 0))
    d["pro_hit"] = d.full & (d.protein >= (protein or np.inf))
    return d


def food_weeks(days):
    """Days hit per week. `days` must start on a Sunday."""
    weeks = days.groupby(lambda day: week_start(day))[["pro_hit", "cal_hit", "full"]].sum().astype(int)
    return weeks.rename_axis("week").reset_index()


def day_types(acts, days):
    """Lifting, Cardio or Rest for each day. Lifting wins when a day has both."""
    lifts = set(acts[acts.activity == "Strength"].date)
    other = acts[acts.activity != "Strength"]
    zone = (other.zone23_min.fillna(0) + other.zone45_min.fillna(0)).groupby(other.date).sum()
    cardio = set(zone[zone >= CARDIO_MIN].index)
    return pd.Series(["Lifting" if d in lifts else "Cardio" if d in cardio else "Rest" for d in days], index=days)


def weight_rate(weight, today):
    """Pounds per week from a straight line through the last 28 days of weigh-ins."""
    recent = weight[weight.index > today - timedelta(days=28)]
    if len(recent) < 4 or (recent.index[-1] - recent.index[0]).days < 14:
        return None
    return float(np.polyfit((recent.index - recent.index[0]).days, recent.to_numpy(), 1)[0] * 7)
