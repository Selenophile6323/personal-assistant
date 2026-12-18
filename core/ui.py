"""Small helpers shared by every page."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st

from core import store
from core.planner import GROUPS, Block, Config

# Chart colours, one per group, always in the same order so a group keeps its colour.
GROUP_ORDER = ["Day job", "Evening shift", "Class", "Travel", "Meals", "Personal", "Free time", "Sleep"]
GROUP_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#6a4ce2", "#d9d6e0", "#3b3355"]
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]

QUOTES = ["Small steps add up.", "Show up, even on slow days.", "Rest is part of the work.",
          "Progress, not perfection.", "You've handled hard days before.", "One task at a time.",
          "Today's effort builds tomorrow.", "Keep going. It's working.", "Done beats perfect.",
          "Learn one new thing today.", "Courage grows with each try.", "Be proud of how far you've come.",
          "Your pace is still progress.", "Start where you are.", "Consistency beats intensity.",
          "Every expert was a beginner.", "Hard work quietly pays off.", "Make today count.",
          "Breathe. Then begin.", "Growth feels like effort."]
MANTRAS = ["I am calm, focused and capable.", "Good opportunities find me.", "I grow a little every day.",
           "My dream role is on its way.", "I deserve rest and success.", "Abundance flows into my life.",
           "I attract the right people.", "I trust my timing.", "I am ready for what I asked for.",
           "My skills open new doors.", "I am healthy, rested and strong.", "Everything I need comes to me.",
           "I am proud of the life I build.", "My hard work turns into wins."]


def config() -> Config:
    return Config(store.get("settings"), store.get("names"), store.get("day_job_hours"),
                  store.get("usual_week"), store.all_overrides())


def now() -> datetime:
    tz = store.get("settings", {}).get("timezone", "America/Vancouver")
    try:
        return datetime.now(ZoneInfo(tz))
    except Exception:
        return datetime.now()


def plan_day_and_minute() -> tuple[date, int]:
    """Today's date and minute. Before 4 AM still counts as the night before."""
    n = now()
    m = n.hour * 60 + n.minute
    if m < 240:
        return n.date() - timedelta(days=1), m + 1440
    return n.date(), m


def tile(label: str, value: str, sub: str = "") -> None:
    """A small bordered card: a label, a big value and a line under it."""
    with st.container(border=True):
        st.caption(label)
        st.markdown(f"<div style='font-size:1.35rem;font-weight:600;line-height:1.3'>{value}</div>",
                    unsafe_allow_html=True)
        if sub:
            st.caption(sub)


def money(x: float) -> str:
    return f"-${abs(x):,.2f}" if x < 0 else f"${x:,.2f}"


def daily(items: list[str], d: date, step: int = 1) -> str:
    """A different line each day, from a fixed list."""
    return items[(d.toordinal() * step) % len(items)]


def sidebar_note() -> None:
    if store.get("is_sample"):
        st.sidebar.info("You're looking at **sample data**. Numbers and names are made up.", icon="ℹ️")
    st.sidebar.caption(f"Saved in `{store.db_path().name}`")


def blocks_frame(blocks: list[Block], day: date, row: str | None = None) -> pd.DataFrame:
    base = datetime.combine(date(2000, 1, 1), datetime.min.time())
    return pd.DataFrame([{
        "row": row or GROUPS[b.kind], "group": GROUPS[b.kind], "what": b.label,
        "start": base + timedelta(minutes=b.start), "end": base + timedelta(minutes=b.end),
        "time": f"{_fmt(b.start)} to {_fmt(b.end)}", "day": day.isoformat(),
    } for b in blocks])


def _fmt(m: int) -> str:
    from core.planner import fmt
    return fmt(m)


def timeline_chart(df: pd.DataFrame, rows: list[str], now_minute: int | None = None,
                   legend: bool = True, height: int = 260) -> alt.Chart:
    base_day = datetime(2000, 1, 1)
    color = alt.Color("group:N", scale=alt.Scale(domain=GROUP_ORDER, range=GROUP_COLORS),
                      legend=alt.Legend(orient="top", title=None) if legend else None)
    bars = alt.Chart(df).mark_bar(cornerRadius=4, height={"band": 0.7}).encode(
        x=alt.X("start:T", title=None, axis=alt.Axis(format="%-I %p", grid=True, gridOpacity=0.3),
                scale=alt.Scale(domain=[base_day + timedelta(hours=5), base_day + timedelta(hours=29)])),
        x2="end:T",
        y=alt.Y("row:N", sort=rows, title=None, axis=alt.Axis(labelLimit=140, ticks=False, domain=False)),
        color=color,
        stroke=alt.value("white"), strokeWidth=alt.value(2),
        tooltip=[alt.Tooltip("what:N", title="What"), alt.Tooltip("time:N", title="When")],
    )
    chart = bars
    if now_minute is not None:
        rule = alt.Chart(pd.DataFrame({"t": [base_day + timedelta(minutes=now_minute)]})).mark_rule(
            color="#191919", strokeWidth=2, strokeDash=[4, 3]).encode(x="t:T")
        chart = bars + rule
    return chart.properties(height=height)
