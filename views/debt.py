import altair as alt
import pandas as pd
import streamlit as st

from core import money as mn
from core import store, ui

today = ui.now().date()
st.title("Debt payoff")

cards = store.get("cards")
payment_default = float(store.get("monthly_card_payment"))
sheet = store.get("spreadsheet_plan")

# ---- the cards -------------------------------------------------------------------------
st.caption("Update balances from your statements. Leave the minimum blank to use a guess "
           "(3% of the balance, at least $10).")
ec = st.data_editor(pd.DataFrame(cards), num_rows="dynamic", hide_index=True, width="stretch",
                    column_config={"name": "Card",
                                   "balance": st.column_config.NumberColumn("Balance", format="$%.2f", min_value=0),
                                   "apr": st.column_config.NumberColumn("Interest rate (APR %)", format="%.2f%%"),
                                   "min_payment": st.column_config.NumberColumn("Minimum payment", format="$%.2f")})
if st.button("Save cards", type="primary"):
    clean = [{"name": r["name"], "balance": float(r["balance"] or 0), "apr": float(r["apr"] or 0),
              "min_payment": None if pd.isna(r["min_payment"]) else float(r["min_payment"])}
             for r in ec.dropna(subset=["name"]).to_dict("records")]
    store.put("cards", clean)
    store.record_balance(today.isoformat(), sum(c["balance"] for c in clean))
    st.rerun()
if any(c.get("min_payment") is None for c in cards):
    st.caption("ℹ️ Minimum payments are guesses until you add them from your statements.")

# ---- the plan -----------------------------------------------------------------------------
c1, c2 = st.columns([2, 1])
pay = c1.slider("Monthly payment to cards ($)", min_value=50.0, max_value=2000.0,
                value=payment_default, step=5.0)
strategy = c2.radio("Pay extra to", ["avalanche", "snowball"], horizontal=False,
                    format_func=lambda s: "Highest interest first" if s == "avalanche" else "Smallest balance first")
if pay != payment_default and st.button(f"Make {ui.money(pay)} my plan"):
    store.put("monthly_card_payment", pay)
    st.rerun()

r = mn.payoff(cards, pay, strategy)
total = sum(float(c["balance"]) for c in cards)
if not r.finished:
    st.error(f"{ui.money(pay)} a month doesn't cover the interest and minimums. Try a bigger payment.")
    st.stop()

debt_free = mn.add_months(today.replace(day=1), r.months)
m1, m2, m3, m4 = st.columns(4)
with m1:
    ui.tile("Owed now", ui.money(total), f"on {len(cards)} cards")
with m2:
    ui.tile("Debt-free by", f"{debt_free:%B %Y}", f"{r.months} months")
with m3:
    ui.tile("Interest you'll pay", ui.money(r.total_interest), f"{ui.money(r.total_paid)} paid in total")
if sheet:
    with m4:
        ui.tile("Your spreadsheet plan", f"{sheet['months']} months", f"{ui.money(sheet['interest'])} interest")

# Balance over time, one line per card.
rows = pd.DataFrame(r.rows)
start_rows = pd.DataFrame([{"month": 0, "card": c["name"], "end_balance": float(c["balance"])} for c in cards
                           if float(c["balance"]) > 0])
line_df = pd.concat([start_rows, rows[["month", "card", "end_balance"]]])
line_df["date"] = line_df.month.apply(lambda m: mn.add_months(today.replace(day=1), int(m)))
names = [c["name"] for c in cards]
chart = alt.Chart(line_df).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=60, filled=True)).encode(
    x=alt.X("date:T", title=None, axis=alt.Axis(format="%b %Y", tickCount="month")),
    y=alt.Y("end_balance:Q", title="Balance", axis=alt.Axis(format="$,.0f")),
    color=alt.Color("card:N", scale=alt.Scale(domain=names, range=ui.SERIES[:len(names)] or ui.SERIES),
                    legend=alt.Legend(orient="top", title=None)),
    tooltip=[alt.Tooltip("card:N", title="Card"), alt.Tooltip("date:T", format="%B %Y", title="End of"),
             alt.Tooltip("end_balance:Q", format="$,.2f", title="Balance")])
st.altair_chart(chart.properties(height=280), width="stretch")

# ---- what if I pay more? -----------------------------------------------------------------
st.subheader("What if I pay a bit more or less?")
options = sorted({max(50.0, pay + d) for d in (-100, 0, 100, 200, 400)})
cmp = []
for amt in options:
    x = mn.payoff(cards, amt, strategy)
    cmp.append({"Monthly payment": amt,
                "Months": x.months if x.finished else None,
                "Debt-free by": f"{mn.add_months(today.replace(day=1), x.months):%b %Y}" if x.finished else "Never",
                "Total interest": x.total_interest if x.finished else None,
                "Compared with your choice": ("same" if abs(r.total_interest - x.total_interest) < 0.01
                                              else f"saves {ui.money(r.total_interest - x.total_interest)}"
                                              if x.total_interest < r.total_interest
                                              else f"costs {ui.money(x.total_interest - r.total_interest)} more")
                if x.finished else ""})
st.dataframe(pd.DataFrame(cmp), hide_index=True, width="stretch",
             column_config={"Monthly payment": st.column_config.NumberColumn(format="$%.2f"),
                            "Total interest": st.column_config.NumberColumn(format="$%.2f")})

with st.expander("Month-by-month schedule"):
    sched = rows.copy()
    sched["Month"] = sched.month.apply(lambda m: f"{mn.add_months(today.replace(day=1), int(m)):%b %Y}")
    st.dataframe(sched[["Month", "card", "start_balance", "interest", "payment", "end_balance"]]
                 .rename(columns={"card": "Card", "start_balance": "Start", "interest": "Interest",
                                  "payment": "Payment", "end_balance": "End"}),
                 hide_index=True, width="stretch",
                 column_config={k: st.column_config.NumberColumn(format="$%.2f")
                                for k in ["Start", "Interest", "Payment", "End"]})

# ---- progress so far -------------------------------------------------------------------------
hist = store.rows("balance_history")
st.subheader("Your progress")
if len(hist) < 2:
    st.caption("Each time you save new balances above, the total is recorded here so you can watch it fall.")
else:
    hdf = pd.DataFrame(hist)
    st.altair_chart(alt.Chart(hdf).mark_line(strokeWidth=2, color="#257de0", point=True).encode(
        x=alt.X("day:T", title=None), y=alt.Y("total:Q", title="Total owed", axis=alt.Axis(format="$,.0f")),
        tooltip=[alt.Tooltip("day:T", title="Date"), alt.Tooltip("total:Q", format="$,.2f", title="Total")]
    ).properties(height=220), width="stretch")
