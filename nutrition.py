"""The Nutrition tab. Data is read live from FatSecret and not saved to the repo."""
from datetime import timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import fatsecret
import metrics as mx
from charts import BLUE, GREEN, GREY, ORANGE, PURPLE, RED, cards, draw, hit_grid, key, layout, rows

MEAL_DAYS = 14
# No log, incomplete, then four protein steps. The steps run toward more contrast in each theme.
NO_LOG = "rgba(136,136,136,.15)"
SHADES = {"light": ["#d3e0f8", "#9dbaf0", "#5f8ce2", "#234c9e"],
          "dark": ["#1d2f55", "#2f4f92", "#5585e0", "#b4ccfa"]}


@st.cache_data(ttl="7d", show_spinner="Loading FatSecret…")
def past_month(creds, month):
    return fatsecret.month(creds, month)


@st.cache_data(ttl="1d", max_entries=6, show_spinner="Loading FatSecret…")
def live_month(creds, month, today):
    """A month that can still change. `today` makes each new day load it again."""
    return fatsecret.month(creds, month), pd.Timestamp.now(tz="America/Chicago")


@st.cache_data(ttl="1d", max_entries=6, show_spinner="Loading meals…")
def fetch_meals(creds, days, today):
    return fatsecret.meals(creds, days)


@st.cache_data(ttl="1d", max_entries=6, show_spinner=False)
def fetch_goal(creds, today):
    return fatsecret.goal_weight(creds)


def refresh():
    for cached in (live_month, fetch_meals, fetch_goal):
        cached.clear()


def load(today):
    """Food and weight since FOOD_START, or {"error": ...}. Finished months are reused for a week."""
    if "fatsecret" not in st.secrets:
        return {"error": None}
    creds = dict(st.secrets["fatsecret"])
    food, weighed, loaded = {}, {}, None
    try:
        for month in pd.date_range(mx.FOOD_START.replace(day=1), today, freq="MS"):
            # Last month stays live for a week, to catch late entries
            if (today - month).days < 31 + 7 and (month.month == today.month or today.day <= 7):
                (eaten, weights), loaded = live_month(creds, month.date(), today.date())
            else:
                eaten, weights = past_month(creds, month.date())
            food.update(eaten)
            weighed.update(weights)
    except Exception as error:  # keep the other tabs working
        return {"error": reason(error)}
    calories, protein = target("CALORIE_TARGET"), target("PROTEIN_TARGET")
    # Starts a week early so "last week" always exists
    first = mx.week_start(mx.FOOD_START) - timedelta(days=7)
    weight = pd.Series(weighed, dtype=float)
    weight.index = pd.to_datetime(weight.index)
    return {"creds": creds, "loaded": loaded, "calories": calories, "protein": protein,
            "days": mx.food_days(food, today, calories, protein, first), "weight": weight.sort_index()}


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
    st.caption(" · ".join(f"{label}: {weeks[col].iloc[-1]}"
                          + (f" (last week {weeks[col].iloc[-2]})" if start > mx.FOOD_START else "")
                          for label, col, on in shown if on))


def averages(days, today, calories, protein):
    st.subheader("Daily average")
    start = mx.week_start(today)
    full = days[days.full]
    now, last = full[full.index >= start], full[(full.index < start) & (full.index >= start - timedelta(days=7))]
    if now.empty:
        st.caption("Shows after your first full day of logging this week.")
        return
    st.caption(f"{len(now)} full day{'s' if len(now) != 1 else ''} this week"
               + (f", compared with {len(last)} last week." if len(last) else "."))
    items = []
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
        items.append((label, f"{value:,}{unit}", note, color))
    cards(items)


def weight_chart(weight, rate, goal, start):
    st.subheader("Weight, lb")
    if weight.empty or weight.index[-1] < start:
        st.caption("No weigh-ins in this range.")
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
    weight, trend = weight[weight.index >= start], trend[trend.index >= start]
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
    st.caption(f"Averages of full days since {days.index[0]:%b %-d, %Y}: {counts}. Cardio days have at least "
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
        by_day = fetch_meals(creds, [d.date() for d in full], today.date())
    except Exception as error:  # keep the rest of the tab working
        st.caption(f"Couldn't load meals. {reason(error)}")
        return
    st.caption(f"Average per day over {len(full)} full day{'s' if len(full) != 1 else ''} "
               f"in the last {MEAL_DAYS} days.")
    names = ["Breakfast", "Lunch", "Dinner", "Other"]
    for col, label, color, unit in [("protein", "Protein", BLUE, " g"), ("calories", "Calories", ORANGE, "")]:
        rows(label, [(n, sum(m.get(n, {}).get(col, 0) for m in by_day.values()) / len(by_day)) for n in names], color, unit)


def calendar(days, today, protein, start):
    st.subheader("Logging calendar")
    past = days[(days.index >= start) & (days.index < today)]
    days = days[days.index >= mx.week_start(start)]
    st.caption((f"{int(past.full.sum())} of {len(past)} days fully logged since {start:%b %-d, %Y}. " if len(past) else "")
               + "Shading shows protein.")
    shades = SHADES["dark" if dark() else "light"]
    base = protein or (past[past.full].protein.mean() if past.full.any() else 100)
    cuts = [round(base * share) for share in (.9, 1, 1.1)]
    level = np.select([~days.logged, ~days.full], [0, 1], 2 + np.digitize(days.protein.fillna(0), cuts))
    level = np.where(days.index < mx.FOOD_START, np.nan, level)
    notes = [f"{d:%a, %b %-d}: " + (f"{r.calories:,.0f} cal, {r.protein:.0f} g protein"
                                    + (" so far" if d == today else " (maybe incomplete)" if r.incomplete else "")
                                    if r.logged else "not logged") for d, r in days.iterrows()]
    pad = -len(days) % 7
    z = np.append(level.astype(float), [np.nan] * pad).reshape(-1, 7).T
    text = np.append(np.array(notes, dtype=object), [""] * pad).reshape(-1, 7).T
    palette = [NO_LOG, GREY] + shades
    scale = [[(i + end) / 6, color] for i, color in enumerate(palette) for end in (0, 1)]
    starts = days.index[::7]
    gap = 3 if len(starts) <= 27 else 1
    fig = go.Figure(go.Heatmap(z=z, x=list(range(len(starts))), y=list(range(7)), text=text, hoverinfo="text",
                               colorscale=scale, zmin=-.5, zmax=5.5, showscale=False, xgap=gap, ygap=gap))
    months = [i for i, d in enumerate(starts) if (i == 0 and d.day < 22) or (i and d.month != starts[i - 1].month)]
    fig.update_xaxes(side="top", range=[-.5, max(13, len(starts)) - .5], tickvals=months, ticktext=[f"{starts[i]:%b}" for i in months], showgrid=False)
    fig.update_yaxes(autorange="reversed", tickvals=[1, 3, 5], ticktext=["Mon", "Wed", "Fri"], showgrid=False, zeroline=False)
    draw(layout(fig, 200), "food_calendar")
    key([(shades[0], f"Under {cuts[0]} g"), (shades[1], f"{cuts[0]}–{cuts[1] - 1}"),
         (shades[2], f"{cuts[1]}–{cuts[2] - 1}"), (shades[3], f"{cuts[2]}+"),
         (GREY, "Today or incomplete"), (NO_LOG, "Not logged")])


def render(data, today, acts, synced, start):
    """`start` is the first day of the chosen range."""
    if "error" in data:
        if data["error"] is None:
            st.info("To show food and weight, add a [fatsecret] section to the app's secrets. See the README.")
        else:
            st.error(f"Couldn't load FatSecret data. {data['error']}")
        return
    creds, calories, protein = data["creds"], data["calories"], data["protein"]
    days, weight = data["days"], data["weight"]
    start = max(start, mx.FOOD_START)
    try:
        goal = fetch_goal(creds, today.date())
    except Exception:  # the chart works without it
        goal = None

    st.button("Refresh food and weight", on_click=refresh)
    st.caption(f"Loaded {data['loaded']:%b %-d at %-I:%M %p}. Loads once a day unless you refresh.")
    if not (calories and protein):
        st.info("To score your days, add CALORIE_TARGET and PROTEIN_TARGET to the app's secrets. See the README.")
    weeks = mx.food_weeks(days)
    rate = mx.weight_rate(weight, today)

    headline(weeks, rate, protein)
    this_week(days, weeks, today, calories, protein)
    averages(days, today, calories, protein)
    weight_chart(weight, rate, goal, start)

    st.subheader("Weeks on target")
    st.caption(f"A check means {mx.FOOD_DAYS} or more days that week.")
    scored = [(label, col, mx.FOOD_DAYS) for label, col, on in
              [("Protein days", "pro_hit", protein), ("Calorie days", "cal_hit", calories),
               ("Full days logged", "full", True)] if on]
    shown = weeks[weeks.week >= mx.week_start(mx.FOOD_START)].iloc[-13:]
    hit_grid(shown, today, scored, first=days.index[days.logged].min() if days.logged.any() else today)

    training_days(days[days.index >= start], acts, synced, calories, protein)
    meal_split(creds, days, today)
    calendar(days, today, protein, start)
    if calories:
        st.caption(f"Days under {mx.INCOMPLETE:.0%} of your calorie target are marked incomplete "
                   "and left out of scores and averages.")
    st.markdown("[Powered by fatsecret](https://www.fatsecret.com)")
