"""The training and recovery tabs, and the page around all five."""
from datetime import timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import metrics as mx
import monthly
import nutrition
from charts import BLUE, GREEN, ORANGE, PURPLE, RED, TEAL, draw, hit_grid, layout

T = mx.TARGETS


def status_line(daily, weeks):
    parts = [f"{weeks.iloc[-1].lift} of {T['lift']} lifts this week"]
    ranges = []
    for col, name in [("hrv", "HRV"), ("resting_hr", "resting heart rate")]:
        b = mx.baseline(daily[col])
        if b:
            where = "below" if b["now"] < b["low"] else "above" if b["now"] > b["high"] else "within"
            ranges.append(f"{name} is {where} your normal range")
    text = parts[0] + "."
    if ranges:
        joined = " and ".join(ranges)
        text += f" {joined[0].upper()}{joined[1:]}."
    st.markdown(f"**{text}**")


def this_week(daily, acts, weeks, today):
    start = mx.week_start(today)
    end = start + timedelta(days=6)
    cur = weeks.iloc[-1]
    last = weeks.iloc[-2] if len(weeks) > 1 else None
    st.subheader(f"This week, {start:%b %-d} to {end:%b %-d}")
    st.caption("Cardio minutes come from heart rate zones in recorded workouts other than Strength.")
    for key, label, unit in [("lift", "Lifting sessions", "lifts"),
                             ("z23", "Moderate cardio (Z2–3), min", "minutes"),
                             ("z45", "Hard cardio (Z4–5), min", "minutes"),
                             ("yoga", f"Yoga, {mx.YOGA_MIN}+ min sessions", "sessions"),
                             ("walk", f"Days with a {mx.WALK_MIN}+ min walk", "days")]:
        previous = "" if last is None else f" · last week {last[key]}"
        st.markdown(f"{label}: **{cur[key]}** of {T[key]}{previous}")
        st.progress(min(1.0, cur[key] / T[key]))
        left = T[key] - cur[key]
        if left == 1:
            unit = unit.removesuffix("s")
        if key == "walk":  # one walk a day counts, so a missed day can't be made up
            walked = ((acts.date == today) & (acts.activity == "Walking")
                      & (acts.minutes.round() >= mx.WALK_MIN)).any()
            possible = (end - today).days + (0 if walked else 1)
            if left > possible:
                st.caption(f"{possible} more possible by Saturday, {end:%b %-d}")
                continue
        st.caption(f"{left} {unit} to go by Saturday, {end:%b %-d}" if left > 0 else "Done for this week")

    st.subheader("Recovery, last 7 days")
    st.caption("Normal range is the average of the 60 days before, plus or minus half a standard deviation.")
    cols = st.columns(2)
    cards = [("hrv", "HRV, ms", None), ("resting_hr", "Resting heart rate", None),
             ("sleep_hours", "Hours asleep", T["sleep"]), ("bed_hours", "Hours in bed", T["bed"])]
    for i, (col, label, target) in enumerate(cards):
        b = mx.baseline(daily[col])
        with cols[i % 2].container(border=True):
            if not b:
                st.metric(label, "—")
                continue
            st.metric(label, f"{b['now']:.1f}")
            if target:
                ok = b["now"] >= target
                note = f"{'Meets' if ok else 'Below'} your {target}-hour target"
            else:
                where = "Below" if b["now"] < b["low"] else "Above" if b["now"] > b["high"] else "Within"
                ok = b["now"] >= b["low"] if col == "hrv" else b["now"] <= b["high"]
                note = f"{where} normal, {b['low']:.1f} to {b['high']:.1f}"
            st.markdown(f":{'green' if ok else 'red'}[{note}]")


def since(start):
    return f"since {start:%b %-d, %Y}"


def daily_chart(series, start, by, key, bars=False, ref=None, normal=False, runs=()):
    """Daily points with a 7-day line, or weekly or monthly averages (`by`)."""
    def cut(data):  # normal ranges come from all the history, then get cut to the range
        return mx.average(data[data.index >= start], by)

    shown = cut(series)
    fig = go.Figure()
    if normal:
        low, high = (cut(edge) for edge in mx.band(series))
        fig.add_trace(go.Scatter(x=low.index, y=low, line_width=0, mode="lines", hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=high.index, y=high, line_width=0, mode="lines", fill="tonexty",
                                 fillcolor="rgba(59,111,212,.18)", hoverinfo="skip"))
    if by == "D":
        average = cut(series.rolling(7, min_periods=1).mean().where(series.notna()))
        if bars:
            fig.add_trace(go.Bar(x=shown.index, y=shown, marker_color=BLUE, opacity=.45, name="Day"))
        else:
            fig.add_trace(go.Scatter(x=shown.index, y=shown, mode="markers", name="Day",
                                     marker=dict(color=BLUE, size=5, opacity=.5)))
        fig.add_trace(go.Scatter(x=average.index, y=average, line=dict(color=BLUE, width=2), name="7-day"))
    elif bars:
        fig.add_trace(go.Bar(x=shown.index, y=shown.round(), marker_color=BLUE, name="Average"))
    else:
        fig.add_trace(go.Scatter(x=shown.index, y=shown.round(1), mode="lines+markers", name="Average",
                                 line=dict(color=BLUE, width=2), marker_size=5))
    for first, last, nights in runs:
        if by != "M" and nights >= 2 and last >= start:
            fig.add_vrect(x0=max(first, start) - timedelta(hours=12), x1=last + timedelta(hours=12),
                          fillcolor=RED, opacity=.2, line_width=0)
    if ref:
        fig.add_hline(y=ref, line_dash="dash", line_color="#888")
    draw(layout(fig), key)


def training(daily, acts, weeks, grid_weeks, today, start, by):
    st.subheader("Targets over time")
    bars = weeks.set_index("week")
    if by == "M":
        months = mx.monthly(daily, acts, today)
        bars = months[months.weeks > 0]
        st.caption("Each bar is the average of the completed weeks that start in that month.")
    for key, label, color in [("lift", "Lifting sessions per week", BLUE),
                              ("z23", "Moderate cardio (Z2–3), minutes per week", ORANGE),
                              ("z45", "Hard cardio (Z4–5), minutes per week", PURPLE),
                              ("yoga", f"Yoga, sessions of {mx.YOGA_MIN}+ minutes per week", TEAL),
                              ("walk", f"Walking, days per week with a {mx.WALK_MIN}+ minute walk", GREEN)]:
        st.markdown(label)
        fig = go.Figure(go.Bar(x=bars.index, y=bars[key].round(1), marker_color=color))
        fig.add_hline(y=T[key], line_dash="dash", line_color="#888")
        draw(layout(fig, 170), key)
    st.markdown("**Weeks on target**")
    hit_grid(grid_weeks, today, [("Lifting", "lift", T["lift"]), ("Moderate cardio", "z23", T["z23"]),
                                 ("Hard cardio", "z45", T["z45"]), ("Yoga twice", "yoga", T["yoga"]),
                                 (f"Walks on {T['walk']} days", "walk", T["walk"]), ("8 h asleep", "sleep", T["sleep"]),
                                 ("9 h in bed", "bed", T["bed"])])

    st.subheader("Daily steps")
    if by != "D":
        st.caption(f"Each bar is a {'weekly' if by == 'W' else 'monthly'} average.")
    daily_chart(daily.steps, start, by, "steps", bars=True)

    st.subheader(f"By activity, {since(start)}")
    recent = acts[acts.date >= start]
    totals = recent.groupby("activity").agg(Sessions=("minutes", "size"), Hours=("minutes", "sum"),
                                            Miles=("miles", "sum"))
    totals["Hours"] = (totals.Hours / 60).round(1)
    totals["Miles"] = totals.Miles.map(lambda m: f"{m:.1f}" if m > 0 else "")
    st.dataframe(totals.sort_values("Hours", ascending=False).rename_axis("Activity"))
    st.subheader("Latest 10 activities")
    latest = acts.sort_values(["date", "id"], ascending=False).head(10)
    st.dataframe(pd.DataFrame({"Date": latest.date.dt.strftime("%b %-d"), "Activity": latest.activity,
                               "Minutes": latest.minutes.round().astype(int),
                               "Miles": latest.miles.map(lambda m: "" if pd.isna(m) else f"{m:.2f}"),
                               "Avg HR": latest.avg_hr}), hide_index=True)


def recovery(daily, start, by):
    runs = mx.flagged_runs(daily)
    st.subheader("Recovery flags")
    st.caption("A flag is two or more nights in a row with HRV low and resting heart rate high, "
               "each by more than one standard deviation of the 60 nights before.")
    flags = [r for r in runs if r[2] >= 2 and r[1] >= start]
    for first, last, nights in reversed(flags):
        st.markdown(f"{first:%b %-d} to {last:%b %-d, %Y}: {nights} nights")
    if not flags:
        st.markdown(f"No flags {since(start)}.")

    grouped = {"W": "weekly", "M": "monthly"}.get(by)
    note = (f"Each point is a {grouped} average and the shading is your normal range." if grouped else
            "Dots are nights, the line is a 7-day average and the shading is your normal range for it.")
    st.subheader("Overnight HRV")
    st.caption(note)
    daily_chart(daily.hrv, start, by, "hrv", normal=True, runs=runs)
    st.subheader("Resting heart rate")
    st.caption(note)
    daily_chart(daily.resting_hr, start, by, "rhr", normal=True, runs=runs)
    st.subheader("Sleep hours")
    st.caption((f"Each point is a {grouped} average. " if grouped else "") + "The dashed line is your 8-hour target.")
    daily_chart(daily.sleep_hours, start, by, "sleep", ref=T["sleep"])

    st.subheader("Bedtime consistency")
    usual = mx.usual_bedtime(daily)
    if usual is None:
        st.caption("Not enough nights yet.")
        return
    last7 = daily.bed_at.iloc[-7:].dropna()
    cols = st.columns(2)
    cols[0].metric("Usual bedtime", mx.clock(usual))
    cols[1].metric("Nights within 30 min, last 7", f"{int(((last7 - usual).abs() <= .5).sum())} of {len(last7)}")
    if not last7.empty:
        cols[0].metric("Earliest, last 7", mx.clock(last7.min()))
        cols[1].metric("Latest, last 7", mx.clock(last7.max()))
    nights = daily[["bed_at", "wake_at"]].dropna()
    nights = mx.average(nights[nights.index >= start], by)
    fig = go.Figure(go.Bar(x=nights.index, y=nights.wake_at - nights.bed_at, base=nights.bed_at,
                           marker_color=BLUE,
                           hovertext=[f"{mx.clock(a)} to {mx.clock(z)}" for a, z in nights.values],
                           hoverinfo="x+text"))
    fig.add_hline(y=usual, line_dash="dash", line_color="#888")
    ticks = list(range(-4, 13, 2))
    fig.update_yaxes(tickvals=ticks, ticktext=[mx.clock(t).replace(":00", "") for t in ticks],
                     autorange="reversed")
    draw(layout(fig, 280), "bed")


def keep_range():
    """Tapping the chosen range again would clear it, so put it back."""
    if st.session_state.range is None:
        st.session_state.range = st.session_state.last_range
    st.session_state.last_range = st.session_state.range


def pick_range(today, first):
    st.session_state.setdefault("range", "90 days")
    st.session_state.setdefault("last_range", "90 days")
    choice = st.segmented_control("Chart range", list(mx.RANGES), key="range", on_change=keep_range)
    start = mx.range_start(choice, today, first)
    short = mx.RANGES[choice] and today - timedelta(days=mx.RANGES[choice] - 1) < first
    st.caption("Changes the charts on Training, Recovery and Nutrition."
               + (f" Garmin data starts {first:%b %-d, %Y}." if short else ""))
    return start, mx.step(choice, today, start)


def render():
    daily, acts, synced = mx.load()
    today = pd.Timestamp.now(tz="America/Chicago").tz_localize(None).normalize()
    recent_weeks = mx.weekly(daily, acts, today, today - timedelta(days=84))

    st.title("Health dashboard")
    status_line(daily, recent_weeks)
    st.caption(f"Last synced {synced:%b %-d at %-I:%M %p}. Weeks run Sunday to Saturday.")
    if today - synced.tz_localize(None).normalize() > timedelta(days=1):
        st.warning("The daily sync hasn't run recently. Check the Actions tab on GitHub.")
    start, by = pick_range(today, daily.index[0])
    one, two, three, four, five = st.tabs(["This week", "Training", "Recovery", "Nutrition", "Monthly"])
    with one:
        this_week(daily, acts, recent_weeks, today)
    with two:
        training(daily, acts, mx.weekly(daily, acts, today, start), recent_weeks, today, start, by)
    with three:
        recovery(daily, start, by)
    with four:  # loaded last, so a slow reply doesn't hold up the Garmin tabs
        food = nutrition.load(today)
        nutrition.render(food, today, acts, synced.tz_localize(None).normalize(), start)
    with five:
        monthly.render(daily, acts, today, food)
