"""Drawing helpers shared by the tabs."""
import pandas as pd
import streamlit as st

import metrics as mx

BLUE, ORANGE, PURPLE, GREEN, RED, GREY, TEAL = "#3b6fd4", "#d0692f", "#7a45a8", "#2f9e6e", "#c94040", "#6b7282", "#1a93a5"
CHART = {"displayModeBar": False, "staticPlot": False}


def layout(fig, height=240):
    fig.update_layout(height=height, margin=dict(l=0, r=0, t=8, b=0), showlegend=False,
                      dragmode=False)
    fig.update_xaxes(fixedrange=True)
    fig.update_yaxes(fixedrange=True)
    return fig


def draw(fig, key):
    st.plotly_chart(fig, config=CHART, key=key, width="stretch")


def hit_grid(weeks, today, rows, first=None):
    """A row of weekly squares per (label, column, target). Weeks before `first` aren't scored."""
    current = mx.week_start(today)
    done = weeks[weeks.week < current]
    if first is not None:
        done = done[done.week >= mx.week_start(first)]
    html = []
    for label, key, target in rows:
        squares = ""
        for _, w in weeks.iterrows():
            hit = w[key] >= target
            style = f"background:{GREEN};color:#fff;" if hit else ""
            if w.week == current:
                style += "outline:2px solid currentColor;"
            squares += (f'<span title="Week of {w.week:%b %-d}: {w[key]}" style="height:22px;line-height:20px;'
                        f'text-align:center;border:1px solid #8886;border-radius:4px;{style}">'
                        f'{"✓" if hit else ""}</span>')
        count = int((done[key] >= target).sum())
        score = f"{count} of {len(done)} weeks" if len(done) else "first week in progress"
        html.append(f'<div style="margin-top:8px">{label}: {score}</div>'
                    f'<div style="display:grid;grid-template-columns:repeat({max(13, len(weeks))},1fr);gap:3px">{squares}</div>')
    st.markdown("".join(html), unsafe_allow_html=True)
    span = f"{weeks.week.iloc[0]:%b %-d} to {weeks.week.iloc[-1]:%b %-d}. " if len(weeks) > 1 else ""
    st.caption(f"{span}The outlined square is this week.")


def rows(title, items, color, unit="", target=None):
    """Labeled horizontal bars, with an optional dashed target line."""
    top = max([value for _, value in items if not pd.isna(value)] + [target or 0]) * 1.05 or 1
    html = f'<div style="font-weight:600;margin-top:4px">{title}</div>'
    for label, value in items:
        if pd.isna(value):
            bar, text = "", "—"
        else:
            bar = (f'<div style="width:{value / top * 100:.1f}%;height:14px;background:{color};'
                   f'border-radius:0 4px 4px 0"></div>')
            text = f"{value:,.0f}{unit}"
        mark = (f'<div style="position:absolute;left:{target / top * 100:.1f}%;top:-4px;height:22px;'
                f'border-left:2px dashed currentColor"></div>') if target else ""
        html += (f'<div style="display:grid;grid-template-columns:84px 1fr 60px;gap:8px;align-items:center;margin:6px 0">'
                 f'<span>{label}</span><div style="position:relative;height:14px">{bar}{mark}</div>'
                 f'<span style="text-align:right">{text}</span></div>')
    st.markdown(f'<div style="margin-bottom:16px">{html}</div>', unsafe_allow_html=True)


def cards(items):
    """Two columns of boxed figures from (label, value, note, note color)."""
    html = "".join(
        f'<div style="border:1px solid #8886;border-radius:8px;padding:10px 12px"><div>{label}</div>'
        f'<div style="font-size:28px;line-height:1.3">{value}</div>'
        f'<div style="font-size:14px;color:{color}">{note}</div></div>' for label, value, note, color in items)
    st.markdown(f'<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:16px">{html}</div>',
                unsafe_allow_html=True)


def key(items):
    """A color key from (color, label) pairs."""
    st.markdown('<div style="display:flex;flex-wrap:wrap;gap:4px 14px;font-size:14px;margin-bottom:16px">' + "".join(
        f'<span><span style="display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;'
        f'vertical-align:-1px;background:{color}"></span>{label}</span>' for color, label in items) + "</div>",
        unsafe_allow_html=True)
