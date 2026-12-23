from datetime import time, timedelta

import pandas as pd
import streamlit as st

from core import appointments as ap
from core import store, ui

today = ui.now().date()
st.title("Appointments")
st.caption("Add anything coming up. The Today page shows a reminder the day before, "
           "and the 📅 button puts it in your phone's calendar with an alert the day before.")

# ---- add one ---------------------------------------------------------------------------
with st.form("new-appointment", clear_on_submit=True):
    st.subheader("Add an appointment")
    a, b, c = st.columns([2, 1, 1])
    title = a.text_input("What is it?", placeholder="Dentist, interview, doctor...")
    day = b.date_input("Date", today + timedelta(days=1), min_value=today, format="MM/DD/YYYY")
    all_day = c.toggle("All day", value=False)
    at = c.time_input("Time", time(10, 0), step=900, help="Ignored for all-day appointments")
    place = st.text_input("Where (optional)")
    notes = st.text_area("Notes (optional)", placeholder="Bring ID, address, phone number...", height=80)
    if st.form_submit_button("Save appointment", type="primary"):
        if not title.strip():
            st.error("Give the appointment a name first.")
        else:
            store.add_appointment({"day": day.isoformat(), "time": None if all_day else at.strftime("%H:%M"),
                                   "title": title.strip(), "place": place.strip(), "notes": notes.strip()})
            st.toast(f"Saved {title.strip()}")
            st.rerun()

# ---- what's coming up -------------------------------------------------------------------
st.subheader("Coming up")
items = ap.upcoming(store.appointments(), today)
if not items:
    st.caption("Nothing yet. Add your first appointment above.")
for a in items:
    with st.container(border=True):
        d = pd.Timestamp(a["day"])
        left, mid, right = st.columns([5, 1, 1], vertical_alignment="center")
        with left:
            st.markdown(f"**{a['title']}**  \n{d:%a %b} {d.day}, {ap.when(a)}"
                        f"{'  ·  ' + a['place'] if a['place'] else ''}  ·  *{ap.days_away(a, today)}*")
            if a["notes"]:
                st.caption(a["notes"])
        mid.download_button("📅", ap.to_ics(a), file_name=f"{a['title'][:30]}.ics", mime="text/calendar",
                            key=f"ics-{a['id']}", help="Add to my phone or computer calendar (alert the day before)")
        if right.button("🗑️", key=f"del-{a['id']}", help="Delete this appointment"):
            store.delete_appointment(a["id"])
            st.rerun()

past = [a for a in store.appointments() if a["day"] < today.isoformat()]
if past:
    with st.expander(f"Past appointments ({len(past)})"):
        st.dataframe(pd.DataFrame([{"Date": a["day"], "Time": ap.when(a), "What": a["title"], "Where": a["place"]}
                                   for a in reversed(past)]), hide_index=True, width="stretch")
