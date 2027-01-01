"""The Nutrition tab. Data is read live from FatSecret and not saved to the repo."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import fatsecret


@st.cache_data(ttl=900, show_spinner="Loading FatSecret…")
def fetch(creds, today):
    return fatsecret.history(creds, today)


def _chart(x, y, key, color, bars=True):
    trace = (go.Bar(x=x, y=y, marker_color=color) if bars
             else go.Scatter(x=x, y=y, mode="lines+markers", line=dict(color=color)))
    fig = go.Figure(trace)
    fig.update_layout(height=220, margin=dict(l=0, r=0, t=8, b=0), showlegend=False, dragmode=False)
    fig.update_xaxes(fixedrange=True, type="date", tickformat="%b %-d", nticks=6)
    if len(x) == 1:
        day = pd.Timestamp(x[0])
        fig.update_xaxes(range=[day - pd.Timedelta(days=3), day + pd.Timedelta(days=3)])
    fig.update_yaxes(fixedrange=True)
    st.plotly_chart(fig, config={"displayModeBar": False}, key=key, width="stretch")


def render(today):
    if "fatsecret" not in st.secrets:
        st.info("To show food and weight, add a [fatsecret] section to the app's secrets. See the README.")
        return
    try:
        food, weight = fetch(dict(st.secrets["fatsecret"]), today.date())
    except Exception as error:  # keep the other tabs working
        message = str(error) if isinstance(error, RuntimeError) else type(error).__name__
        st.error(f"Couldn't load FatSecret data. {message}")
        return

    columns = [("calories", "Calories", ""), ("protein", "Protein", " g"),
               ("carbohydrate", "Carbs", " g"), ("fat", "Fat", " g")]

    st.subheader("Today so far")
    now = food.get(today.date())
    cols = st.columns(2)
    for i, (key, label, unit) in enumerate(columns):
        cols[i % 2].metric(label, f"{now[key]:,.0f}{unit}" if now else "—")

    # Today is left out of averages because it isn't finished
    week = [v for d, v in food.items() if 0 < (today.date() - d).days <= 7]
    st.subheader("Average, previous 7 days")
    if week:
        st.caption(f"Based on {len(week)} logged day{'s' if len(week) != 1 else ''}.")
        cols = st.columns(2)
        for i, (key, label, unit) in enumerate(columns):
            cols[i % 2].metric(label, f"{sum(v[key] for v in week) / len(week):,.0f}{unit}")
    else:
        st.caption("Shows once you've logged food on an earlier day.")

    if food:
        days = list(food)
        st.subheader("Calories by day")
        _chart(days, [food[d]["calories"] for d in days], "cal", "#d0692f")
        st.subheader("Protein by day, g")
        _chart(days, [food[d]["protein"] for d in days], "protein", "#3b6fd4")

    st.subheader("Weight, lb")
    if weight:
        latest = list(weight)[-1]
        st.metric(f"Last weigh-in, {latest:%b %-d}", f"{weight[latest]:.1f}")
        _chart(list(weight), [round(v, 1) for v in weight.values()], "weight", "#7a45a8", bars=False)
    else:
        st.caption("No weigh-ins in the last 90 days.")

    st.markdown("[Powered by fatsecret](https://www.fatsecret.com)")
