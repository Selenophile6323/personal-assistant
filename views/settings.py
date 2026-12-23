import json
from datetime import time

import pandas as pd
import streamlit as st

from core import store, sync, sync_ui
from core.planner import DAY_NAMES

st.title("Settings")
sync_ui.account_box()
s = store.get("settings")
names = store.get("names")
hours = store.get("day_job_hours")
hm = lambda v: time(*map(int, v.split(":")))  # noqa: E731

with st.form("settings"):
    st.subheader("Sleep, water and travel")
    a, b, c = st.columns(3)
    sleep = a.number_input("Sleep goal (hours)", 5.0, 10.0, float(s["sleep_hours"]), 0.25)
    water = b.number_input("Water goal (glasses)", 4, 16, int(s["water_goal"]))
    every = c.selectbox("Water reminder every", [60, 90, 120, 150, 180],
                        index=[60, 90, 120, 150, 180].index(int(s["water_every_min"])),
                        format_func=lambda v: f"{v} min")
    a, b, c = st.columns(3)
    to = a.number_input("Travel to the shift (min)", 0, 180, int(s["travel_to_min"]), 5)
    home = b.number_input("Travel home (min)", 0, 180, int(s["travel_home_min"]), 5)
    wake = c.number_input("Wake up before the day job (min)", 15, 120, int(s["wake_before_day_job_min"]), 5)

    st.subheader("Class")
    a, b, c = st.columns(3)
    cname = a.text_input("Class name", names["class"])
    cstart = b.time_input("Starts", hm(s["class_start"]), step=900)
    clen = c.number_input("Length (min)", 15, 240, int(s["class_min"]), 15)

    st.subheader("Jobs")
    a, b = st.columns(2)
    dj = a.text_input("Day job name", names["day_job"])
    djw = b.text_input("Day job where", names["day_job_where"])
    a, b = st.columns(2)
    djs = a.time_input("Day job usually starts", hm(hours["start"]), step=900)
    dje = b.time_input("Day job usually ends", hm(hours["end"]), step=900)
    sk = st.text_input("Evening shift job name", names["shift"])

    tz = st.text_input("Time zone", s["timezone"], help="For example America/Vancouver or America/Edmonton")

    st.subheader("Reminders")
    rem = store.get("reminders")
    labels = {"water": "Water", "meals": "Meals and snacks", "shift_prep": "Shift prep and leaving",
              "class": "Class", "bedtime": "Bedtime", "wake_up": "Wake-up"}
    cols = st.columns(3)
    new_rem = {k: cols[i % 3].toggle(v, rem.get(k, False)) for i, (k, v) in enumerate(labels.items())}

    if st.form_submit_button("Save settings", type="primary"):
        store.put("settings", {**s, "sleep_hours": sleep, "water_goal": water, "water_every_min": every,
                               "travel_to_min": to, "travel_home_min": home, "wake_before_day_job_min": wake,
                               "class_start": cstart.strftime("%H:%M"), "class_min": clen, "timezone": tz})
        store.put("names", {**names, "class": cname, "day_job": dj, "day_job_where": djw, "shift": sk})
        store.put("day_job_hours", {"start": djs.strftime("%H:%M"), "end": dje.strftime("%H:%M")})
        store.put("reminders", new_rem)
        st.success("Saved.")

# ---- usual week ------------------------------------------------------------------------
st.subheader("Your usual week")
st.caption("Shift times as HH:MM in 24-hour time. Leave both blank for no shift, or tick "
           "'time not known' if you're working but don't have the time yet.")
usual = store.get("usual_week")
uw = pd.DataFrame([{
    "Day": DAY_NAMES[i], names["day_job"]: u["day_job"],
    "Shift starts": u["shift"][0] if isinstance(u["shift"], list) else "",
    "Shift ends": u["shift"][1] if isinstance(u["shift"], list) else "",
    "Time not known": u["shift"] == "tbd"} for i, u in enumerate(usual)])
ed = st.data_editor(uw, hide_index=True, width="stretch", disabled=["Day"])
if st.button("Save usual week", type="primary"):
    out, bad = [], []
    for r in ed.to_dict("records"):
        s1, s2 = (r["Shift starts"] or "").strip(), (r["Shift ends"] or "").strip()
        if r["Time not known"]:
            shift = "tbd"
        elif s1 and s2:
            try:
                hm(s1), hm(s2)
                shift = [s1, s2]
            except ValueError:
                bad.append(r["Day"])
                shift = None
        else:
            shift = None
        out.append({"day_job": bool(r[names["day_job"]]), "shift": shift})
    if bad:
        st.error(f"Check the times for {', '.join(bad)} (use HH:MM, like 16:30).")
    else:
        store.put("usual_week", out)
        st.success("Saved.")

# ---- your data --------------------------------------------------------------------------
st.subheader("Your data")
st.download_button("Download a backup (JSON)", json.dumps(store.export_all(), indent=2),
                   "assistant-backup.json", mime="application/json")
with st.expander("Start over"):
    if sync.signed_in_as():
        st.write("Sign out of sharing at the top of this page first. Otherwise the shared data would come straight back.")
        st.stop()
    st.write("This deletes everything you've logged and changed, and reloads the starting profile.")
    if st.checkbox("Yes, I want to delete my logged data"):
        if st.button("Delete and start over", type="primary"):
            store.reset()
            st.session_state.clear()
            st.rerun()
