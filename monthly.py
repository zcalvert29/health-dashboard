"""The Monthly tab: every month of training, recovery, food and weight."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import metrics as mx
from charts import BLUE, GREEN, ORANGE, PURPLE, cards, draw, layout

T = mx.TARGETS
# column, name, unit, decimals, color, bars or line
MEASURES = [("lift", "Lifts per week", "", 1, BLUE, True),
            ("z23", "Moderate cardio, min per week", "", 0, ORANGE, True),
            ("z45", "Hard cardio, min per week", "", 0, PURPLE, True),
            ("sleep", "Hours asleep", "", 1, BLUE, False),
            ("hrv", "HRV, ms", "", 1, BLUE, False),
            ("rhr", "Resting heart rate", "", 1, BLUE, False),
            ("steps", "Daily steps", "", 0, GREEN, True),
            ("calories", "Calories per day", "", 0, ORANGE, True),
            ("protein", "Protein per day", " g", 0, BLUE, True),
            ("weight", "Weight, lb", "", 1, PURPLE, False)]


def number(value, decimals, unit=""):
    return "—" if pd.isna(value) else f"{value:,.{decimals}f}{unit}"


def comparison(months):
    now = months.iloc[-1]
    last = months.iloc[-2] if len(months) > 1 else None
    st.subheader(f"{months.index[-1]:%B} so far")
    st.caption("Lifting and cardio count completed weeks that start in the month. "
               "The rest averages the month's days.")
    items = []
    for col, name, unit, decimals, _, _ in MEASURES:
        note = ""
        if last is not None and not pd.isna(last[col]):
            note = f"{months.index[-2]:%B}: {number(last[col], decimals, unit)}"
        items.append((name, number(now[col], decimals, unit), note, "inherit"))
    cards(items)


def chart(months, col, name, decimals, color, bars, target):
    data = months[col]
    if data.notna().sum() == 0:
        return
    st.markdown(f"**{name}**")
    text = [number(v, decimals) if not pd.isna(v) else "" for v in data] if len(data) <= 8 and (bars or not target) else None
    hover = "%{x|%b %Y}: %{y:,." + str(decimals) + "f}<extra></extra>"
    if bars:
        fig = go.Figure(go.Bar(x=data.index, y=data, marker_color=color, width=20 * 86400000, text=text,
                               textposition="outside", cliponaxis=False, hovertemplate=hover))
        fig.update_yaxes(visible=False, range=[0, max(data.max(), target or 0) * 1.25 or 1])
    else:
        fig = go.Figure(go.Scatter(x=data.index, y=data, mode="lines+markers+text" if text else "lines+markers",
                                   text=text, textposition="top center", cliponaxis=False,
                                   line=dict(color=color, width=2), marker_size=8, hovertemplate=hover))
        values = list(data.dropna()) + ([target] if target else [])
        pad = max((max(values) - min(values)) * .3, .5)
        fig.update_yaxes(visible=text is None, range=[min(values) - pad, max(values) + pad * 1.3])
    if target:
        fig.add_hline(y=target, line_dash="dash", line_color="#888")
    edge = pd.Timedelta(days=16)
    fig.update_xaxes(type="date", range=[data.index[0] - edge, data.index[-1] + edge], showgrid=False,
                     tick0=data.index[0], dtick=f"M{-(-len(data) // 8)}", tickformat="%b\n%Y")
    draw(layout(fig, 170), f"month_{col}")


def table(months, first, calories, protein):
    rows = []
    for month, m in months[::-1].iterrows():
        row = {"Month": f"{month:%b %Y}" + ("*" if month < first else "")}
        for col, name, unit, decimals, _, _ in MEASURES:
            row[name] = number(m[col], decimals, unit)
            if col in ("lift", "z23", "z45"):
                row[{"lift": "Lift weeks hit", "z23": "Moderate weeks hit", "z45": "Hard weeks hit"}[col]] = (
                    f"{m[f'{col}_hit']:.0f} of {m.weeks:.0f}" if m.weeks else "—")
            if col == "sleep":
                row["Hours in bed"] = number(m.bed, 1)
            for food, hit, on in (("calories", "cal_hit", calories), ("protein", "pro_hit", protein)):
                if col == food and on:
                    row[f"{food.capitalize()} days hit"] = "—" if pd.isna(m.full) else f"{m[hit]:.0f} of {m.full:.0f}"
        row["Weight change, lb"] = "—" if pd.isna(m.weight_change) else f"{m.weight_change:+.1f}"
        rows.append(row)
    st.subheader("All months")
    st.dataframe(pd.DataFrame(rows), hide_index=True, column_config={"Month": st.column_config.Column(pinned=True)})
    if months.index[0] < first:
        st.caption(f"*Garmin data starts {first:%b %-d, %Y}, so that month is partial.")


def render(daily, acts, today, data):
    """`data` is the result of nutrition.load()."""
    months = mx.monthly(daily, acts, today, data.get("days"), data.get("weight"))
    calories, protein = data.get("calories"), data.get("protein")
    if data.get("error"):
        st.warning(f"Food and weight are missing because FatSecret couldn't load. {data['error']}")
    comparison(months)
    st.subheader("Month by month")
    st.caption(f"Dashed lines are your targets. Food and weight start in {mx.FOOD_START:%B %Y}.")
    targets = {"lift": T["lift"], "z23": T["z23"], "z45": T["z45"], "sleep": T["sleep"],
               "calories": calories, "protein": protein}
    for col, name, _, decimals, color, bars in MEASURES:
        chart(months, col, name, decimals, color, bars, targets.get(col))
    table(months, daily.index[0], calories, protein)
