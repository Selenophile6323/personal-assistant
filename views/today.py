from datetime import timedelta

import altair as alt
import pandas as pd
import streamlit as st

from core import appointments as ap
from core import money as mn
from core import store, ui
from core.planner import GROUPS, dur, fmt, now_and_next, plan_week, reminders

cfg = ui.config()
today, minute = ui.plan_day_and_minute()
monday = today - timedelta(days=today.weekday())
plan = plan_week(monday, cfg)[today.weekday()]
key = today.isoformat()
settings = store.get("settings")
ver = st.session_state.get("data_version", 0)     # goes up when the phone sends changes, so boxes redraw

st.title(f"{today:%A, %B} {today.day}")
st.markdown(f"*“{ui.daily(ui.QUOTES, today)}”*  \n✨ {ui.daily(ui.MANTRAS, today, 5)}")

# ---- appointment reminders (the day before, and on the day) ---------------------------
appts = store.appointments()
cal_today = ui.now().date()
for a in ap.on_day(appts, cal_today):
    st.info(f"**Today:** {a['title']} {'at ' + ap.when(a) if a['time'] else '(all day)'}"
            f"{', ' + a['place'] if a['place'] else ''}", icon="📌")
for a in ap.reminders_for(appts, cal_today):
    st.warning(f"**Reminder, tomorrow:** {a['title']}, {ap.when(a)}"
               f"{', ' + a['place'] if a['place'] else ''}" + (f". {a['notes']}" if a['notes'] else ""), icon="🔔")

# ---- headline tiles ------------------------------------------------------------
cur, nxt = now_and_next(plan, minute)
c1, c2, c3 = st.columns(3)
with c1:
    ui.tile("Now", cur.label if cur else "Nothing planned", f"until {fmt(cur.end)}" if cur else "")
with c2:
    ui.tile("Next", nxt.label if nxt else "Nothing else today", f"at {fmt(nxt.start)}" if nxt else "")
with c3:
    ui.tile("Tonight", f"Bed by {fmt(plan.bed)}", f"{dur(plan.sleep)} of sleep, alarm at {fmt(plan.next_wake)}")

for w in plan.warnings:
    st.warning(w, icon="⚠️")
for n in plan.notes:
    st.caption(f"💡 {n}")

# ---- today's timeline ------------------------------------------------------------
tl = [b for b in plan.timeline()]
rows = [g for g in ui.GROUP_ORDER if g in {GROUPS[b.kind] for b in tl}]
st.altair_chart(ui.timeline_chart(ui.blocks_frame(tl, today), rows, now_minute=minute, legend=False,
                                  height=40 * len(rows) + 40), width="stretch")

left, right = st.columns([3, 2], gap="large")

# ---- checklist ---------------------------------------------------------------------
with left:
    st.subheader("Today's checklist")
    done = store.done_items(key)
    items = [b for b in plan.timeline() if b.kind not in ("free", "sleep")]
    ticked = 0
    for b in items:
        was = b.key in done
        now_val = st.checkbox(f"**{fmt(b.start)}**  {b.label}", value=was, key=f"chk-{ver}-{key}-{b.key}")
        if now_val != was:
            store.set_done(key, b.key, now_val)
        ticked += now_val
    st.progress(ticked / max(1, len(items)), text=f"{ticked} of {len(items)} done")

# ---- water ------------------------------------------------------------------------
with right:
    st.subheader("Water")
    goal = int(settings["water_goal"])
    glasses = store.water(key)
    a, b, c = st.columns([1, 2, 1])
    if a.button("−1", width="stretch", help="Remove a glass"):
        store.set_water(key, glasses - 1)
        st.rerun()
    b.markdown(f"<div style='text-align:center;font-size:1.6rem'><b>{glasses}</b> / {goal} glasses</div>",
               unsafe_allow_html=True)
    if c.button("+1 glass", width="stretch", help="Add a glass", type="primary"):
        store.set_water(key, glasses + 1)
        st.rerun()
    st.progress(min(1.0, glasses / goal))

    start = today - timedelta(days=13)
    hist = store.water_history(start.isoformat(), key)
    wdf = pd.DataFrame([{"day": (start + timedelta(days=i)).isoformat(),
                         "glasses": hist.get((start + timedelta(days=i)).isoformat(), 0)} for i in range(14)])
    bars = alt.Chart(wdf).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color="#00b894").encode(
        x=alt.X("day:T", title=None, axis=alt.Axis(format="%b %-d", labelAngle=0, tickCount=4)),
        y=alt.Y("glasses:Q", title="Glasses"),
        tooltip=[alt.Tooltip("day:T", title="Day", format="%a %b %-d"), "glasses:Q"])
    goal_line = alt.Chart(pd.DataFrame({"g": [goal]})).mark_rule(strokeDash=[4, 3], color="#666666").encode(y="g:Q")
    st.altair_chart((bars + goal_line).properties(height=160, title="Last 14 days"), width="stretch")

    st.subheader("Reminders today")
    upcoming = [r for r in reminders(plan, store.get("reminders"), int(settings["water_every_min"]))
                if r[0] >= minute]
    if upcoming:
        for t, text in upcoming[:6]:
            st.write(f"🔔 **{fmt(t)}**  {text}")
        if len(upcoming) > 6:
            st.caption(f"and {len(upcoming) - 6} more")
    else:
        st.caption("No more reminders today.")

# ---- money this week ----------------------------------------------------------------
st.divider()
st.subheader("Money coming up (next 7 days)")
fin_today = ui.now().date()
pays = [p for p in mn.paydays(store.get("income"), fin_today, 6) if p["date"] <= fin_today + timedelta(days=7)]
bills_all = store.get("bills")
bills = mn.bill_dates(bills_all, fin_today, 7)
m1, m2 = st.columns(2)
with m1:
    if pays:
        for p in pays:
            st.write(f"💵 **{p['date']:%a %b} {p['date'].day}**: payday from {p['from']}")
    else:
        st.caption("No paydays this week.")
with m2:
    for bl in bills:
        st.write(f"🧾 **{bl['date']:%a %b} {bl['date'].day}**: {bl['bill']} {ui.money(bl['amount'])}")
    missing = [b["bill"] for b in bills_all if not b.get("due_day")]
    if missing:
        st.caption(f"Add due days on the Budget page to see these here: {', '.join(missing)}.")
    elif not bills:
        st.caption("No bills due this week.")

with st.expander("➕ Log an expense"):
    cats = [b["item"] for b in store.get("budget")] + ["Other"]
    with st.form("quick-expense", clear_on_submit=True):
        f1, f2 = st.columns(2)
        amt = f1.number_input("Amount ($)", min_value=0.0, step=1.0, format="%.2f")
        cat = f2.selectbox("Category", cats)
        desc = st.text_input("What was it?")
        meth = st.radio("Paid with", ["Debit", "Credit", "Cash"], horizontal=True)
        if st.form_submit_button("Save expense", type="primary") and amt > 0:
            store.add_expense(fin_today.isoformat(), cat, desc, amt, meth)
            st.toast(f"Saved {ui.money(amt)} for {cat}")

# ---- gratitude -------------------------------------------------------------------------
st.divider()
st.subheader("Three good things today")
saved = store.gratitude(key)
for i in range(3):
    val = st.text_input(f"Good thing {i + 1}", value=saved[i], key=f"grat-{ver}-{key}-{i}",
                        label_visibility="collapsed", placeholder=f"Good thing {i + 1}")
    if val != saved[i]:
        store.set_gratitude(key, i, val)
written = sum(1 for i in range(3) if st.session_state.get(f"grat-{ver}-{key}-{i}"))
st.caption("All three written. Sleep well." if written == 3 else f"{written} of 3 written.")
