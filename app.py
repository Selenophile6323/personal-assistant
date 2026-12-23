"""Personal assistant: one app for your day and your money.

Run it with:   streamlit run app.py
"""

import streamlit as st

from core import sync_ui, ui

st.set_page_config(page_title="Personal assistant", page_icon="🗓️", layout="wide")

pages = [
    st.Page("views/today.py", title="Today", icon="☀️", default=True),
    st.Page("views/schedule.py", title="Schedule", icon="🗓️"),
    st.Page("views/appointments.py", title="Appointments", icon="📌"),
    st.Page("views/budget.py", title="Budget", icon="💵"),
    st.Page("views/debt.py", title="Debt payoff", icon="📉"),
    st.Page("views/settings.py", title="Settings", icon="⚙️"),
]

ui.sidebar_note()
page = st.navigation(pages)
sync_ui.fetch_from_phone()     # does nothing unless you've signed in on the Settings page
page.run()
sync_ui.send_to_phone()
