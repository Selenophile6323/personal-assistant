from datetime import time, timedelta

import pandas as pd
import streamlit as st

from core import store, ui
from core.planner import DAY_NAMES, dur, fmt, plan_week, to_hhmm

cfg = ui.config()
names = store.get("names")
today, minute = ui.plan_day_and_minute()
ver = st.session_state.get("data_version", 0)

st.title("Schedule")

# ---- pick a week -----------------------------------------------------------------
if "week_offset" not in st.session_state:
    st.session_state.week_offset = 0
a, b, c, d = st.columns([1, 1, 1, 3])
if a.button("◀ Previous", width="stretch"):
    st.session_state.week_offset -= 1
if b.button("This week", width="stretch"):
    st.session_state.week_offset = 0
if c.button("Next ▶", width="stretch"):
    st.session_state.week_offset += 1
monday = today - timedelta(days=today.weekday()) + timedelta(weeks=st.session_state.week_offset)
d.markdown(f"#### Week of {monday:%B} {monday.day}")

# ---- this week's weekend shifts ---------------------------------------------------
# Weekend shift times change every week, so they get their own quick form.
weekend = [monday + timedelta(days=5), monday + timedelta(days=6)]
unknown = [d for d in weekend if cfg.spec(d)["shift"] == "tbd"]
with st.expander(f"Weekend {names['shift']} shifts this week" + (" (times needed)" if unknown else ""),
                 expanded=bool(unknown)):
    st.caption("Pick when each shift starts. The end time is worked out from the shift length.")
    with st.form(f"weekend-{monday}"):
        length = st.number_input("Shift length (hours)", min_value=1.0, max_value=12.0, step=0.5,
                                 value=float(cfg.settings.get("weekend_shift_hours", 5)))
        cols = st.columns(2)
        picks = []
        for col, d in zip(cols, weekend):
            sh = cfg.spec(d)["shift"]
            start = time(*divmod(sh[0], 60)) if isinstance(sh, list) else time(13, 0)
            with col:
                st.markdown(f"**{d:%A %b} {d.day}**")
                working = st.toggle("Working", value=sh is not None, key=f"work-{ver}-{d}")
                begins = st.time_input("Starts", start, step=900, key=f"start-{ver}-{d}")
            picks.append((d, working, begins))
        if st.form_submit_button("Save weekend", type="primary"):
            for d, working, begins in picks:
                if working:
                    s = begins.hour * 60 + begins.minute
                    shift = [to_hhmm(s), to_hhmm(s + round(length * 60))]
                else:
                    shift = None
                store.set_day_override(d.isoformat(), {"day_job": False, "shift": shift})
            st.rerun()

week = plan_week(monday, cfg)

# ---- the week at a glance ------------------------------------------------------------
frames, rows = [], []
for p in week:
    label = f"{p.day:%a %b} {p.day.day}" + (" ✎" if p.edited else "")
    rows.append(label)
    frames.append(ui.blocks_frame([x for x in p.timeline() if x.kind != "meal"], p.day, row=label))
df = pd.concat(frames)
st.altair_chart(ui.timeline_chart(df, rows, height=320), width="stretch")
st.caption("Each bar runs from 5 AM to 5 AM the next morning. Meals are left out here; they're in the day details. "
           "✎ marks a day you changed.")

# ---- week summary table -----------------------------------------------------------------
summary = pd.DataFrame([{
    "Day": f"{p.day:%a %b} {p.day.day}",
    names["day_job"]: "Yes" if p.spec["day_job"] else "",
    names["shift"]: (f"{fmt(p.spec['shift'][0])} to {fmt(p.spec['shift'][1])}" if isinstance(p.spec["shift"], list)
                     else "Time not known yet" if p.spec["shift"] == "tbd" else ""),
    "Class": "Recording" if p.misses_class else "Live",
    "Wake": fmt(p.wake), "Bed": fmt(p.bed), "Sleep": dur(p.sleep),
    "Heads up": str(len(p.warnings)) if p.warnings else "",
} for p in week])
st.dataframe(summary, hide_index=True, width="stretch")

# ---- one day in detail -------------------------------------------------------------------
st.subheader("Day details")
default = today.weekday() if st.session_state.week_offset == 0 else 0
pick = st.radio("Day", [f"{p.day:%a} {p.day.day}" for p in week], index=default, horizontal=True,
                label_visibility="collapsed")
p = week[[f"{x.day:%a} {x.day.day}" for x in week].index(pick)]

left, right = st.columns([3, 2], gap="large")
with left:
    for w in p.warnings:
        st.warning(w, icon="⚠️")
    for n in p.notes:
        st.caption(f"💡 {n}")
    tl = p.timeline()
    st.dataframe(pd.DataFrame([{"Start": fmt(x.start), "End": fmt(x.end), "What": x.label} for x in tl]),
                 hide_index=True, width="stretch", height=35 * (len(tl) + 1) + 3)

# ---- change this day -------------------------------------------------------------------
with right:
    st.markdown(f"**Change {p.day:%A %B} {p.day.day}**")
    st.caption("Only this date changes. Your usual week is on the Settings page.")
    sp, hours = p.spec, store.get("day_job_hours")
    t = lambda m: time(*divmod(m % 1440, 60))  # noqa: E731
    with st.form(f"override-{p.day}"):
        dj = st.toggle(f"Working {names['day_job']}", value=sp["day_job"])
        h1, h2 = st.columns(2)
        dj_s = h1.time_input("Starts", t(sp["dj_start"]), step=900)
        dj_e = h2.time_input("Ends", t(sp["dj_end"]), step=900)
        mode_opts = ["No shift", "Shift", "Working, time not known yet"]
        mode_now = 1 if isinstance(sp["shift"], list) else 2 if sp["shift"] == "tbd" else 0
        mode = st.radio(names["shift"], mode_opts, index=mode_now)
        s_s, s_e = (sp["shift"] if isinstance(sp["shift"], list) else (990, 1290))
        k1, k2 = st.columns(2)
        sk_s = k1.time_input("Shift starts", t(s_s), step=900)
        sk_e = k2.time_input("Shift ends", t(s_e), step=900)
        save, undo = st.columns(2)
        if save.form_submit_button("Save this day", type="primary", width="stretch"):
            shift = ([sk_s.strftime("%H:%M"), sk_e.strftime("%H:%M")] if mode == "Shift"
                     else "tbd" if mode.startswith("Working") else None)
            store.set_day_override(p.day.isoformat(), {
                "day_job": dj, "dj_start": dj_s.strftime("%H:%M"), "dj_end": dj_e.strftime("%H:%M"),
                "shift": shift})
            st.rerun()
        if undo.form_submit_button("Back to usual", width="stretch", disabled=not p.edited):
            store.set_day_override(p.day.isoformat(), None)
            st.rerun()
