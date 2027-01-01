"""Calculations behind the dashboard. No Streamlit here."""
import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parent / "data"
TARGETS = {"lift": 3, "z23": 150, "z45": 45, "sleep": 8, "bed": 9}
FOOD_DAYS = 5         # good days that put a week on target for food
INCOMPLETE = 0.6      # days under this share of the calorie target look half logged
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
        rows.append({
            "week": start,
            "lift": int((a.activity == "Strength").sum()),
            "z23": int(round(cardio.zone23_min.sum())),
            "z45": int(round(cardio.zone45_min.sum())),
            "sleep": round(d.sleep_hours.mean(), 1),
            "bed": round(d.bed_hours.mean(), 1),
        })
        start += timedelta(days=7)
    return pd.DataFrame(rows)


def monthly(weeks, today):
    """Completed weeks averaged by the month each starts in."""
    done = weeks[weeks.week < week_start(today)]
    rows = []
    for month, w in done.groupby(done.week.dt.to_period("M")):
        row = {"Month": month.strftime("%b %Y"), "Lifts per week": round(w.lift.mean(), 1),
               "Moderate min": int(round(w.z23.mean())), "Hard min": int(round(w.z45.mean()))}
        for key, label in [("lift", "Lift hit"), ("z23", "Moderate hit"), ("z45", "Hard hit")]:
            row[label] = f"{(w[key] >= TARGETS[key]).sum()} of {len(w)}"
        row["Sleep h"] = round(w.sleep.mean(), 1)
        row["In bed h"] = round(w.bed.mean(), 1)
        rows.append(row)
    return pd.DataFrame(rows)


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
