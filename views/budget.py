import calendar
from datetime import date, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from core import money as mn
from core import store, ui

today = ui.now().date()
st.title("Budget")

# ---- pick a month -------------------------------------------------------------------
months = [mn.add_months(date(today.year, today.month, 1), -i) for i in range(12)]
month = st.selectbox("Month", months, format_func=lambda d: f"{d:%B %Y}")
m_start = month
m_end = date(month.year, month.month, calendar.monthrange(month.year, month.month)[1])

# ---- income -----------------------------------------------------------------------------
take_home = float(store.get("take_home"))
is_est = bool(store.get("take_home_is_estimate"))
deposits = store.rows("deposits", m_start.isoformat(), m_end.isoformat())
actual = sum(x["amount"] for x in deposits)
budget = store.get("budget")
budgeted = sum(float(b["budget"]) for b in budget)
expenses = store.rows("expenses", m_start.isoformat(), m_end.isoformat())
spent = sum(e["amount"] for e in expenses)

c1, c2, c3, c4 = st.columns(4)
with c1:
    ui.tile("Take-home pay", ui.money(take_home), "✏️ estimate" if is_est else "confirmed")
with c2:
    ui.tile("Paycheques logged", ui.money(actual), f"{len(deposits)} this month")
with c3:
    ui.tile("Budgeted", ui.money(budgeted), f"{len(budget)} items")
with c4:
    ui.tile("Left for credit cards", ui.money(take_home - budgeted), "take-home minus budget")
if is_est:
    st.info("Take-home pay is still an **estimate**. Log your real paycheques below, then update it "
            "under *Income settings*.", icon="✏️")

tab_spend, tab_budget, tab_bills, tab_pay = st.tabs(["Spending", "Budget plan", "Bills", "Paydays & income"])

# ---- spending ------------------------------------------------------------------------------
with tab_spend:
    cats = [b["item"] for b in budget] + ["Other"]
    with st.form("add-expense", clear_on_submit=True):
        st.markdown("**Log an expense**")
        f1, f2, f3 = st.columns(3)
        day = f1.date_input("Date", today if m_start <= today <= m_end else m_start)
        amt = f2.number_input("Amount ($)", min_value=0.0, step=1.0, format="%.2f")
        cat = f3.selectbox("Category", cats)
        g1, g2 = st.columns([2, 1])
        desc = g1.text_input("Description")
        meth = g2.selectbox("Paid with", ["Debit", "Credit", "Cash"])
        if st.form_submit_button("Save", type="primary") and amt > 0:
            store.add_expense(day.isoformat(), cat, desc, amt, meth)
            st.rerun()

    if not expenses:
        st.caption("No expenses logged for this month yet.")
    else:
        by_cat = pd.DataFrame(expenses).groupby("category")["amount"].sum()
        comp = pd.DataFrame([{"category": b["item"], "budget": float(b["budget"]),
                              "spent": float(by_cat.get(b["item"], 0))} for b in budget
                             if b["item"] != "Savings"])
        if "Other" in by_cat:
            comp.loc[len(comp)] = ["Other", 0.0, float(by_cat["Other"])]
        comp["status"] = comp.apply(lambda r: "Over budget" if r.spent > r.budget else "Within budget", axis=1)
        comp["left"] = comp.budget - comp.spent
        order = comp.category.tolist()

        st.markdown(f"**Spent {ui.money(spent)} this month** (bars) against each budget (grey tick)")
        base = alt.Chart(comp).encode(y=alt.Y("category:N", sort=order, title=None,
                                              axis=alt.Axis(ticks=False, domain=False)))
        tips = [alt.Tooltip("category:N", title="Category"), alt.Tooltip("spent:Q", format="$,.2f", title="Spent"),
                alt.Tooltip("budget:Q", format="$,.2f", title="Budget"),
                alt.Tooltip("left:Q", format="$,.2f", title="Left")]
        bars = base.mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, height={"band": 0.6}).encode(
            x=alt.X("spent:Q", title="Dollars", axis=alt.Axis(format="$,.0f")),
            color=alt.Color("status:N", scale=alt.Scale(domain=["Within budget", "Over budget"],
                                                        range=["#257de0", "#ec4647"]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=tips)
        ticks = base.mark_tick(color="#666666", thickness=2, size=22).encode(x="budget:Q", tooltip=tips)
        st.altair_chart((bars + ticks).properties(height=34 * len(comp) + 40), width="stretch")

        tbl = pd.DataFrame(expenses)[["id", "day", "category", "description", "amount", "method"]]
        st.dataframe(tbl.drop(columns="id").rename(columns=str.title), hide_index=True, width="stretch",
                     column_config={"Amount": st.column_config.NumberColumn(format="$%.2f")})
        d1, d2, d3 = st.columns([3, 1, 1])
        choice = d1.selectbox("Delete an expense", tbl.to_dict("records"), index=None,
                              format_func=lambda r: f"{r['day']} · {r['category']} · {ui.money(r['amount'])} "
                                                    f"{r['description'] or ''}", placeholder="Pick one to delete")
        if d2.button("Delete", disabled=choice is None, width="stretch"):
            store.delete_row("expenses", choice["id"])
            st.rerun()
        d3.download_button("Download CSV", tbl.to_csv(index=False), f"expenses-{month:%Y-%m}.csv",
                           width="stretch")

# ---- budget plan ------------------------------------------------------------------------
with tab_budget:
    st.caption("Change any amount or add a row, then press Save. Savings are money you set aside.")
    edited = st.data_editor(pd.DataFrame(budget), num_rows="dynamic", hide_index=True, width="stretch",
                            column_config={"item": "Item",
                                           "budget": st.column_config.NumberColumn("Monthly budget", format="$%.2f",
                                                                                   min_value=0),
                                           "note": "Note"})
    if st.button("Save budget", type="primary"):
        clean = edited.dropna(subset=["item"]).fillna({"budget": 0, "note": ""})
        store.put("budget", clean.to_dict("records"))
        st.rerun()

# ---- bills ------------------------------------------------------------------------------
with tab_bills:
    bills = store.get("bills")
    if any(not b.get("due_day") for b in bills):
        st.info("Some bills have no due day yet. Add the day of the month each one is due, so they show "
                "on the Today page.", icon="🗓️")
    eb = st.data_editor(pd.DataFrame(bills), num_rows="dynamic", hide_index=True, width="stretch",
                        column_config={"bill": "Bill",
                                       "amount": st.column_config.NumberColumn("Amount", format="$%.2f", min_value=0),
                                       "due_day": st.column_config.NumberColumn("Due day of month", min_value=1,
                                                                                max_value=31, step=1)})
    if st.button("Save bills", type="primary"):
        clean = eb.dropna(subset=["bill"])
        store.put("bills", [{"bill": r["bill"], "amount": float(r["amount"] or 0),
                             "due_day": None if pd.isna(r["due_day"]) else int(r["due_day"])}
                            for r in clean.to_dict("records")])
        st.rerun()
    upcoming = mn.bill_dates(store.get("bills"), today, 31)
    if upcoming:
        st.markdown("**Due in the next 31 days**")
        st.dataframe(pd.DataFrame([{"Date": f"{u['date']:%a %b} {u['date'].day}", "Bill": u["bill"],
                                    "Amount": u["amount"]} for u in upcoming]), hide_index=True,
                     column_config={"Amount": st.column_config.NumberColumn(format="$%.2f")})

# ---- paydays and income -------------------------------------------------------------------
with tab_pay:
    income = store.get("income")
    per = store.get("per_paycheck")
    notes = store.get("payday_notes") or {}
    skip = set(store.get("no_transfer_days") or [])
    st.markdown(f"**Next paydays**, with the transfers you planned: {ui.money(per['savings'])} to savings and "
                f"{ui.money(per['cards'])} to credit cards each time.")
    pays = mn.paydays(income, today - timedelta(days=14), 10)
    st.dataframe(pd.DataFrame([{
        "Date": f"{p['date']:%a %b} {p['date'].day}", "From": p["from"],
        "To savings": 0 if p["date"].isoformat() in skip else per["savings"],
        "To cards": 0 if p["date"].isoformat() in skip else per["cards"],
        "Note": notes.get(p["date"].isoformat(), "Past" if p["date"] < today else ""),
    } for p in pays]), hide_index=True, width="stretch",
        column_config={"To savings": st.column_config.NumberColumn(format="$%.2f"),
                       "To cards": st.column_config.NumberColumn(format="$%.2f")})

    st.markdown("**Log a paycheque** (what actually landed in your account)")
    with st.form("deposit", clear_on_submit=True):
        p1, p2, p3 = st.columns(3)
        dday = p1.date_input("Date", today)
        src = p2.selectbox("From", [i["source"] for i in income] + ["Other"])
        damt = p3.number_input("Amount ($)", min_value=0.0, step=10.0, format="%.2f")
        if st.form_submit_button("Save paycheque", type="primary") and damt > 0:
            store.add_deposit(dday.isoformat(), src, damt)
            st.rerun()
    all_dep = store.rows("deposits")
    if all_dep:
        st.dataframe(pd.DataFrame(all_dep).drop(columns="id").rename(columns=str.title), hide_index=True,
                     column_config={"Amount": st.column_config.NumberColumn(format="$%.2f")})

    with st.expander("Income settings"):
        gross = sum(mn.gross_per_month(i["hourly"], i["hours_per_week"]) for i in income)
        st.caption(f"Gross pay from your hourly rates: about {ui.money(gross)} a month before tax.")
        ei = st.data_editor(pd.DataFrame(income), hide_index=True, width="stretch",
                            column_config={"source": "Job",
                                           "hourly": st.column_config.NumberColumn("Hourly", format="$%.2f"),
                                           "hours_per_week": st.column_config.NumberColumn("Hours / week"),
                                           "first_payday": "A past payday (YYYY-MM-DD)",
                                           "every_days": st.column_config.NumberColumn("Paid every (days)")})
        th = st.number_input("Take-home pay per month ($)", value=take_home, step=50.0)
        est = st.checkbox("This is still an estimate", value=is_est)
        s1, s2 = st.columns(2)
        sv = s1.number_input("To savings each paycheque ($)", value=float(per["savings"]), step=10.0)
        cd = s2.number_input("To cards each paycheque ($)", value=float(per["cards"]), step=10.0)
        if st.button("Save income settings", type="primary"):
            store.put("income", ei.to_dict("records"))
            store.put("take_home", th)
            store.put("take_home_is_estimate", est)
            store.put("per_paycheck", {"savings": sv, "cards": cd})
            st.rerun()
