"""The Nutrition tab. Data is read live from FatSecret and not saved to the repo."""
from datetime import timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import fatsecret
import metrics as mx
from charts import BLUE, GREEN, GREY, ORANGE, PURPLE, RED, draw, hit_grid, key, layout, rows

MEAL_DAYS = 14
# No log, incomplete, then four protein steps. The steps run toward more contrast in each theme.
NO_LOG = "rgba(136,136,136,.15)"
SHADES = {"light": ["#d3e0f8", "#9dbaf0", "#5f8ce2", "#234c9e"],
          "dark": ["#1d2f55", "#2f4f92", "#5585e0", "#b4ccfa"]}


@st.cache_data(ttl=900, show_spinner="Loading FatSecret…")
def fetch(creds, today, days):
    return fatsecret.history(creds, today, days)


@st.cache_data(ttl=3600, show_spinner="Loading meals…")
def fetch_meals(creds, days):
    return fatsecret.meals(creds, days)


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_goal(creds):
    return fatsecret.goal_weight(creds)


def reason(error):
    return str(error) if isinstance(error, RuntimeError) else type(error).__name__


def dark():
    return st.context.theme.type == "dark"


def target(name):
    """A number from the app's secrets, or None."""
    try:
        return float(st.secrets.get(name, 0)) or None
    except (TypeError, ValueError):
        return None


def headline(weeks, rate, protein):
    parts = []
    if protein:
        parts.append(f"{weeks.pro_hit.iloc[-1]} of {mx.FOOD_DAYS} protein days this week.")
    if rate is not None:
        steady = abs(rate) < .05
        parts.append("Weight is steady." if steady else
                     f"Weight is trending {'down' if rate < 0 else 'up'} {abs(rate):.1f} lb a week.")
    if parts:
        st.markdown(f"**{' '.join(parts)}**")


def this_week(days, weeks, today, calories, protein):
    start = mx.week_start(today)
    st.subheader(f"This week, {start:%b %-d} to {start + timedelta(days=6):%b %-d}")
    rules = []
    if protein:
        rules.append(f"Protein days reach {protein:,.0f} g.")
    if calories:
        rules.append(f"Calorie days stay at or under {calories:,.0f}, the dashed line.")
    st.caption(" ".join(rules + ["Today counts once it's over."]))

    week = days.reindex(pd.date_range(start, periods=7))
    names = ["Today" if d == today else f"{d:%a}" for d in week.index]
    colors, patterns = [], []
    for _, d in week.iterrows():
        full = d.full is True or d.full == 1
        colors.append(GREY if not full else BLUE if not calories else GREEN if d.cal_hit else GREY)
        patterns.append("" if full else "/")
    st.markdown("**Calories**")
    fig = go.Figure(go.Bar(x=names, y=week.calories, marker=dict(color=colors, pattern_shape=patterns),
                           text=["" if pd.isna(v) else f"{v:,.0f}" for v in week.calories],
                           textposition=["inside" if p == "" else "outside" for p in patterns],
                           insidetextanchor="start", insidetextfont_color="#fff", textangle=0,
                           cliponaxis=False, hovertemplate="%{x}: %{y:,.0f} cal<extra></extra>"))
    if calories:
        fig.add_hline(y=calories, line_dash="dash", line_color="#888")
    top = max(week.calories.max() if week.calories.notna().any() else 0, calories or 0) or 1
    fig.update_yaxes(visible=False, range=[0, top * 1.15])
    fig.update_xaxes(categoryorder="array", categoryarray=names, range=[-.5, 6.5])
    fig.update_layout(bargap=.12)
    draw(layout(fig, 200), "food_week")

    st.markdown("**Protein, g**")
    cells = ""
    for day, d in week.iterrows():
        hit = d.pro_hit is True or d.pro_hit == 1
        style = f"background:{GREEN};color:#fff;font-weight:600;" if hit else ""
        if day == today:
            style += "outline:2px solid currentColor;"
        text = "" if pd.isna(d.protein) else f"{d.protein:.0f}{'✓' if hit else ''}"
        cells += (f'<span style="height:30px;line-height:28px;text-align:center;font-size:14px;'
                  f'border:1px solid #8886;border-radius:4px;{style}">{text}</span>')
    st.markdown(f'<div style="display:grid;grid-template-columns:repeat(7,1fr);gap:6px;margin-bottom:8px">{cells}</div>',
                unsafe_allow_html=True)
    hatch = f"repeating-linear-gradient(45deg,{GREY} 0 2px,transparent 2px 5px)"
    if calories:
        key([(GREEN, "On target"), (GREY, "Over calories"), (hatch, "Today or incomplete")])
    shown = [("Protein days", "pro_hit", protein), ("Calorie days", "cal_hit", calories), ("Full days logged", "full", 1)]
    st.caption(" · ".join(f"{label}: {weeks[col].iloc[-1]} (last week {weeks[col].iloc[-2]})"
                          for label, col, on in shown if on))


def averages(days, today, calories, protein):
    st.subheader("Daily average")
    start = mx.week_start(today)
    full = days[days.full]
    now, last = full[full.index >= start], full[(full.index < start) & (full.index >= start - timedelta(days=7))]
    if now.empty:
        st.caption("Shows after your first full day of logging this week.")
        return
    st.caption(f"{len(now)} full day{'s' if len(now) != 1 else ''} this week, compared with {len(last)} last week.")
    cards = ""
    for col, label, unit in [("calories", "Calories", ""), ("protein", "Protein", " g"),
                             ("carbohydrate", "Carbs", " g"), ("fat", "Fat", " g")]:
        value = round(now[col].mean())
        note, color = "", "inherit"
        if len(last):
            change = value - round(last[col].mean())
            note = f"{'▲' if change > 0 else '▼'} {abs(change):,}{unit} vs. last week" if change else "Same as last week"
            # Red only when the change is the wrong way and the average misses the target
            if col == "calories" and calories and change:
                color = GREEN if change < 0 else RED if value > calories else color
            if col == "protein" and protein and change:
                color = GREEN if change > 0 else RED if value < protein else color
        cards += (f'<div style="border:1px solid #8886;border-radius:8px;padding:10px 12px"><div>{label}</div>'
                  f'<div style="font-size:28px;line-height:1.3">{value:,}{unit}</div>'
                  f'<div style="font-size:14px;color:{color}">{note}</div></div>')
    st.markdown(f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:16px">{cards}</div>',
                unsafe_allow_html=True)


def weight_chart(weight, rate, goal):
    st.subheader("Weight, lb")
    if weight.empty:
        st.caption("No weigh-ins in the last 90 days.")
        return
    trend = weight.ewm(halflife=pd.Timedelta(days=7), times=weight.index).mean()
    text = f"Trend weight {trend.iloc[-1]:.1f}"
    if goal:
        gap = trend.iloc[-1] - goal
        text += f", {abs(gap):.1f} {'above' if gap > 0 else 'below'} your goal of {goal:.0f}"
    text += f". Last weigh-in {weight.iloc[-1]:.1f} on {weight.index[-1]:%b %-d}. Dots are weigh-ins."
    if rate is None:
        text += " The weekly rate shows after two weeks of regular weigh-ins."
    st.caption(text)
    color = "#a172cf" if dark() else PURPLE
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=weight.index, y=weight.round(1), mode="markers", name="Weigh-in",
                             marker=dict(color=color, size=7, opacity=.45)))
    fig.add_trace(go.Scatter(x=trend.index, y=trend.round(1), name="Trend", line=dict(color=color, width=3)))
    if goal:
        fig.add_hline(y=goal, line_dash="dash", line_color="#888", annotation_text="Goal",
                      annotation_position="top left")
        low, high = min(goal, weight.min()), max(goal, weight.max())
        fig.update_yaxes(range=[low - 1.5, high + 1.5])
    fig.update_xaxes(type="date", tickformat="%b %-d", nticks=6)
    if len(weight) == 1:
        day = weight.index[0]
        fig.update_xaxes(range=[day - timedelta(days=3), day + timedelta(days=3)])
    draw(layout(fig, 230), "weight")


def training_days(days, acts, synced, calories, protein):
    st.subheader("Food on training days")
    # Workouts are only known for days before the last sync
    full = days[days.full & (days.index < synced)]
    if full.empty:
        st.caption("Shows after your first full day of logging.")
        return
    types = mx.day_types(acts, full.index)
    names = ["Lifting", "Cardio", "Rest"]
    counts = ", ".join(f"{(types == n).sum()} {n.lower()}" for n in names)
    st.caption(f"Averages of full days since {days.index[0]:%b %-d}: {counts}. Cardio days have at least "
               f"{mx.CARDIO_MIN} minutes in Zone 2 or higher and no lifting."
               + (" Dashed lines are your targets." if calories or protein else ""))
    means = full.groupby(types)[["calories", "protein"]].mean().reindex(names)
    rows("Protein", list(means.protein.items()), BLUE, " g", protein)
    rows("Calories", list(means.calories.items()), ORANGE, "", calories)


def meal_split(creds, days, today):
    st.subheader("Meals")
    full = days[days.full & (days.index >= today - timedelta(days=MEAL_DAYS))].index
    if full.empty:
        st.caption("Shows after your first full day of logging.")
        return
    try:
        by_day = fetch_meals(creds, [d.date() for d in full])
    except Exception as error:  # keep the rest of the tab working
        st.caption(f"Couldn't load meals. {reason(error)}")
        return
    st.caption(f"Average per day over {len(full)} full day{'s' if len(full) != 1 else ''} "
               f"in the last {MEAL_DAYS} days.")
    names = ["Breakfast", "Lunch", "Dinner", "Other"]
    for col, label, color, unit in [("protein", "Protein", BLUE, " g"), ("calories", "Calories", ORANGE, "")]:
        rows(label, [(n, sum(m.get(n, {}).get(col, 0) for m in by_day.values()) / len(by_day)) for n in names], color, unit)


def calendar(days, today, protein):
    st.subheader("Logging calendar")
    past = days[days.index < today]
    st.caption(f"{int(past.full.sum())} of the last {len(past)} days fully logged. Shading shows protein.")
    shades = SHADES["dark" if dark() else "light"]
    base = protein or (past[past.full].protein.mean() if past.full.any() else 100)
    cuts = [round(base * share) for share in (.9, 1, 1.1)]
    level = np.select([~days.logged, ~days.full], [0, 1], 2 + np.digitize(days.protein.fillna(0), cuts))
    notes = [f"{d:%a, %b %-d}: " + (f"{r.calories:,.0f} cal, {r.protein:.0f} g protein"
                                    + (" so far" if d == today else " (maybe incomplete)" if r.incomplete else "")
                                    if r.logged else "not logged") for d, r in days.iterrows()]
    pad = -len(days) % 7
    z = np.append(level.astype(float), [np.nan] * pad).reshape(-1, 7).T
    text = np.append(np.array(notes, dtype=object), [""] * pad).reshape(-1, 7).T
    palette = [NO_LOG, GREY] + shades
    scale = [[(i + end) / 6, color] for i, color in enumerate(palette) for end in (0, 1)]
    starts = days.index[::7]
    fig = go.Figure(go.Heatmap(z=z, x=list(range(len(starts))), y=list(range(7)), text=text, hoverinfo="text",
                               colorscale=scale, zmin=-.5, zmax=5.5, showscale=False, xgap=3, ygap=3))
    months = [i for i, d in enumerate(starts) if (i == 0 and d.day < 22) or (i and d.month != starts[i - 1].month)]
    fig.update_xaxes(side="top", tickvals=months, ticktext=[f"{starts[i]:%b}" for i in months], showgrid=False)
    fig.update_yaxes(autorange="reversed", tickvals=[1, 3, 5], ticktext=["Mon", "Wed", "Fri"], showgrid=False, zeroline=False)
    draw(layout(fig, 200), "food_calendar")
    key([(shades[0], f"Under {cuts[0]} g"), (shades[1], f"{cuts[0]}–{cuts[1] - 1}"),
         (shades[2], f"{cuts[1]}–{cuts[2] - 1}"), (shades[3], f"{cuts[2]}+"),
         (GREY, "Today or incomplete"), (NO_LOG, "Not logged")])


def render(today, acts, synced):
    if "fatsecret" not in st.secrets:
        st.info("To show food and weight, add a [fatsecret] section to the app's secrets. See the README.")
        return
    creds = dict(st.secrets["fatsecret"])
    first = mx.week_start(today - timedelta(days=84))  # the same 13 weeks as the Training tab
    try:
        food, weighed = fetch(creds, today.date(), (today - first).days + 1)
    except Exception as error:  # keep the other tabs working
        st.error(f"Couldn't load FatSecret data. {reason(error)}")
        return
    try:
        goal = fetch_goal(creds)
    except Exception:  # the chart works without it
        goal = None

    calories, protein = target("CALORIE_TARGET"), target("PROTEIN_TARGET")
    if not (calories and protein):
        st.info("To score your days, add CALORIE_TARGET and PROTEIN_TARGET to the app's secrets. See the README.")
    days = mx.food_days(food, today, calories, protein, first)
    weeks = mx.food_weeks(days)
    weight = pd.Series(weighed, dtype=float)
    weight.index = pd.to_datetime(weight.index)
    rate = mx.weight_rate(weight, today)

    headline(weeks, rate, protein)
    this_week(days, weeks, today, calories, protein)
    averages(days, today, calories, protein)
    weight_chart(weight, rate, goal)

    st.subheader("Weeks on target")
    st.caption(f"A check means {mx.FOOD_DAYS} or more days that week.")
    scored = [(label, col, mx.FOOD_DAYS) for label, col, on in
              [("Protein days", "pro_hit", protein), ("Calorie days", "cal_hit", calories),
               ("Full days logged", "full", True)] if on]
    hit_grid(weeks, today, scored, first=days.index[days.logged].min() if days.logged.any() else today)

    training_days(days, acts, synced, calories, protein)
    meal_split(creds, days, today)
    calendar(days, today, protein)
    if calories:
        st.caption(f"Days under {mx.INCOMPLETE:.0%} of your calorie target are marked incomplete "
                   "and left out of scores and averages.")
    st.markdown("[Powered by fatsecret](https://www.fatsecret.com)")
