"""The three tabs."""
from datetime import timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import metrics as mx
import nutrition

T = mx.TARGETS
BLUE, ORANGE, PURPLE, GREEN, RED = "#3b6fd4", "#d0692f", "#7a45a8", "#2f9e6e", "#c94040"
CHART = {"displayModeBar": False, "staticPlot": False}


def layout(fig, height=240):
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=8, b=0), showlegend=False,
                      dragmode=False)
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    return fig


def draw(fig, key):
    st.plotly_chart(fig, config=CHART, key=key, width="stretch")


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


def this_week(daily, weeks, today):
    start = mx.week_start(today)
    end = start + timedelta(days=6)
    cur = weeks.iloc[-1]
    last = weeks.iloc[-2] if len(weeks) > 1 else None
    st.subheader(f"This week, {start:%b %-d} to {end:%b %-d}")
    st.caption("Cardio minutes come from heart rate zones in recorded workouts other than Strength.")
    for key, label, unit in [("lift", "Lifting sessions", "lifts"),
                             ("z23", "Moderate cardio (Z2–3), min", "minutes"),
                             ("z45", "Hard cardio (Z4–5), min", "minutes")]:
        previous = "" if last is None else f" · last week {last[key]}"
        st.markdown(f"{label}: **{cur[key]}** of {T[key]}{previous}")
        st.progress(min(1.0, cur[key] / T[key]))
        left = T[key] - cur[key]
        if left == 1 and unit == "lifts":
            unit = "lift"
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


def hit_grid(weeks, today):
    current = mx.week_start(today)
    done = weeks[weeks.week < current]
    html = []
    for label, key in [("Lifting", "lift"), ("Moderate cardio", "z23"), ("Hard cardio", "z45"),
                       ("8 h asleep", "sleep"), ("9 h in bed", "bed")]:
        squares = ""
        for _, w in weeks.iterrows():
            hit = w[key] >= T[key]
            style = f"background:{GREEN};color:#fff;" if hit else ""
            if w.week == current:
                style += "outline:2px solid currentColor;"
            squares += (f'<span title="Week of {w.week:%b %-d}: {w[key]}" style="height:22px;line-height:20px;'
                        f'text-align:center;border:1px solid #8886;border-radius:4px;{style}">'
                        f'{"✓" if hit else ""}</span>')
        count = int((done[key] >= T[key]).sum())
        html.append(f'<div style="margin-top:8px">{label}: {count} of {len(done)} weeks</div>'
                    f'<div style="display:grid;grid-template-columns:repeat({len(weeks)},1fr);gap:3px">{squares}</div>')
    st.markdown("".join(html), unsafe_allow_html=True)
    st.caption(f"{weeks.week.iloc[0]:%b %-d} to {weeks.week.iloc[-1]:%b %-d}. The outlined square is this week.")


def daily_chart(series, days, key, bars=False, ref=None, normal=False, runs=()):
    shown = series.iloc[-days:]
    average = series.rolling(7, min_periods=1).mean().where(series.notna()).iloc[-days:]
    fig = go.Figure()
    if normal:
        low, high = mx.band(series)
        fig.add_trace(go.Scatter(x=shown.index, y=low.iloc[-days:], line_width=0, hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=shown.index, y=high.iloc[-days:], line_width=0, fill="tonexty",
                                 fillcolor="rgba(59,111,212,.18)", hoverinfo="skip"))
    if bars:
        fig.add_trace(go.Bar(x=shown.index, y=shown, marker_color=BLUE, opacity=.45, name="Day"))
    else:
        fig.add_trace(go.Scatter(x=shown.index, y=shown, mode="markers", name="Day",
                                 marker=dict(color=BLUE, size=5, opacity=.5)))
    fig.add_trace(go.Scatter(x=average.index, y=average, line=dict(color=BLUE, width=2), name="7-day"))
    for first, last, nights in runs:
        if nights >= 2 and last >= shown.index[0]:
            fig.add_vrect(x0=first - timedelta(hours=12), x1=last + timedelta(hours=12),
                          fillcolor=RED, opacity=.2, line_width=0)
    if ref:
        fig.add_hline(y=ref, line_dash="dash", line_color="#888")
    draw(layout(fig), key)


def training(daily, acts, weeks, today):
    st.subheader("Targets over time")
    view = st.radio("View", ["Weekly", "Monthly"], horizontal=True, label_visibility="collapsed")
    if view == "Weekly":
        for key, label, color in [("lift", "Lifting sessions per week", BLUE),
                                  ("z23", "Moderate cardio (Z2–3), minutes per week", ORANGE),
                                  ("z45", "Hard cardio (Z4–5), minutes per week", PURPLE)]:
            st.markdown(label)
            fig = go.Figure(go.Bar(x=weeks.week, y=weeks[key], marker_color=color))
            fig.add_hline(y=T[key], line_dash="dash", line_color="#888")
            draw(layout(fig, 170), key)
        st.markdown("**Weeks on target**")
        hit_grid(weeks, today)
    else:
        st.caption("Averages of completed weeks, grouped by the month each starts in.")
        st.dataframe(mx.monthly(weeks, today), hide_index=True)

    st.subheader("Daily steps")
    days = st.radio("Range", [30, 90], horizontal=True, format_func=lambda d: f"{d} days", key="r1")
    daily_chart(daily.steps, days, "steps", bars=True)

    recent = acts[acts.date > today - timedelta(days=90)]
    st.subheader("By activity, last 90 days")
    totals = recent.groupby("activity").agg(Sessions=("minutes", "size"), Hours=("minutes", "sum"),
                                            Miles=("miles", "sum"))
    totals["Hours"] = (totals.Hours / 60).round(1)
    totals["Miles"] = totals.Miles.map(lambda m: f"{m:.1f}" if m > 0 else "")
    st.dataframe(totals.sort_values("Hours", ascending=False).rename_axis("Activity"))
    st.subheader("Latest 10 activities")
    latest = recent.sort_values(["date", "id"], ascending=False).head(10)
    st.dataframe(pd.DataFrame({"Date": latest.date.dt.strftime("%b %-d"), "Activity": latest.activity,
                               "Minutes": latest.minutes.round().astype(int),
                               "Miles": latest.miles.map(lambda m: "" if pd.isna(m) else f"{m:.2f}"),
                               "Avg HR": latest.avg_hr}), hide_index=True)


def recovery(daily):
    runs = mx.flagged_runs(daily)
    st.subheader("Recovery flags")
    st.caption("A flag is two or more nights in a row with HRV low and resting heart rate high, "
               "each by more than one standard deviation of the 60 nights before.")
    cutoff = daily.index[-1] - timedelta(days=90)
    flags = [r for r in runs if r[2] >= 2 and r[1] > cutoff]
    for first, last, nights in reversed(flags):
        st.markdown(f"{first:%b %-d} to {last:%b %-d}: {nights} nights")
    if not flags:
        st.markdown("No flags in the last 90 days.")

    days = st.radio("Range", [30, 90], horizontal=True, format_func=lambda d: f"{d} days", key="r2")
    note = "Dots are nights, the line is a 7-day average and the shading is your normal range for it."
    st.subheader("Overnight HRV")
    st.caption(note)
    daily_chart(daily.hrv, days, "hrv", normal=True, runs=runs)
    st.subheader("Resting heart rate")
    st.caption(note)
    daily_chart(daily.resting_hr, days, "rhr", normal=True, runs=runs)
    st.subheader("Sleep hours")
    st.caption("The dashed line is your 8-hour target.")
    daily_chart(daily.sleep_hours, days, "sleep", ref=T["sleep"])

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
    nights = daily[["bed_at", "wake_at"]].iloc[-days:].dropna()
    fig = go.Figure(go.Bar(x=nights.index, y=nights.wake_at - nights.bed_at, base=nights.bed_at,
                           marker_color=BLUE,
                           hovertext=[f"{mx.clock(a)} to {mx.clock(z)}" for a, z in nights.values],
                           hoverinfo="x+text"))
    fig.add_hline(y=usual, line_dash="dash", line_color="#888")
    ticks = list(range(-4, 13, 2))
    fig.update_yaxes(tickvals=ticks, ticktext=[mx.clock(t).replace(":00", "") for t in ticks],
                     autorange="reversed")
    draw(layout(fig, 280), "bed")


def render():
    daily, acts, synced = mx.load()
    today = pd.Timestamp.now(tz="America/Chicago").tz_localize(None).normalize()
    # Weeks shown cover the last 90 days
    weeks = mx.weekly(daily, acts, today, today - timedelta(days=84))

    st.title("Health dashboard")
    status_line(daily, weeks)
    st.caption(f"Last synced {synced:%b %-d at %-I:%M %p}. Weeks run Sunday to Saturday.")
    if today - synced.tz_localize(None).normalize() > timedelta(days=1):
        st.warning("The daily sync hasn't run recently. Check the Actions tab on GitHub.")
    one, two, three, four = st.tabs(["This week", "Training", "Recovery", "Nutrition"])
    with one:
        this_week(daily, weeks, today)
    with two:
        training(daily, acts, weeks, today)
    with three:
        recovery(daily)
    with four:
        nutrition.render(today)
