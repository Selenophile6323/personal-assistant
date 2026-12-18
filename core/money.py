"""Money maths: paydays, bills and the credit card payoff plan.

No Streamlit code here either, so it is easy to test (tests/test_money.py).
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta


def gross_per_month(hourly: float, hours_per_week: float) -> float:
    return round(hourly * hours_per_week * 52 / 12, 2)


def paydays(income: list[dict], start: date, count: int) -> list[dict]:
    """The next paydays on or after `start`, from each job's first payday and pay cycle."""
    out = []
    for job in income:
        d = date.fromisoformat(job["first_payday"])
        step = timedelta(days=int(job.get("every_days", 14)))
        while d < start:
            d += step
        for _ in range(count):
            out.append({"date": d, "from": job["source"]})
            d += step
    return sorted(out, key=lambda x: x["date"])[:count]


def bill_dates(bills: list[dict], start: date, days: int) -> list[dict]:
    """Bills that fall due between `start` and `start + days` (bills with no due day are skipped)."""
    out = []
    end = start + timedelta(days=days)
    d = date(start.year, start.month, 1)
    while d <= end:
        last = calendar.monthrange(d.year, d.month)[1]
        for b in bills:
            if not b.get("due_day"):
                continue
            due = date(d.year, d.month, min(int(b["due_day"]), last))
            if start <= due <= end:
                out.append({"date": due, "bill": b["bill"], "amount": b["amount"]})
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return sorted(out, key=lambda x: x["date"])


def guess_minimum(balance: float) -> float:
    """A common Canadian card minimum: 3% of the balance, at least $10. Replace with your statement's."""
    return round(min(balance, max(10.0, balance * 0.03)), 2)


@dataclass
class PayoffResult:
    months: int
    total_interest: float
    total_paid: float
    rows: list[dict]          # one row per card per month
    finished: bool            # False if the payment can't keep up with the interest


def payoff(cards: list[dict], monthly_payment: float, strategy: str = "avalanche",
           max_months: int = 600) -> PayoffResult:
    """Simulate paying the cards down month by month.

    Each month: interest is added (APR / 12), every card gets its minimum,
    and whatever is left goes to one target card:
      * avalanche: the highest interest rate first (saves the most money)
      * snowball:  the smallest balance first (quick wins)
    """
    bal = {c["name"]: float(c["balance"]) for c in cards if float(c["balance"]) > 0}
    apr = {c["name"]: float(c["apr"]) / 100 for c in cards}
    mins = {c["name"]: float(c.get("min_payment") or guess_minimum(float(c["balance"]))) for c in cards}
    rows, total_interest, total_paid, month = [], 0.0, 0.0, 0

    while bal and month < max_months:
        month += 1
        interest = {k: round(v * apr[k] / 12, 2) for k, v in bal.items()}
        owed = {k: bal[k] + interest[k] for k in bal}
        pay = {k: min(owed[k], mins[k]) for k in bal}
        left = monthly_payment - sum(pay.values())
        if strategy == "snowball":
            order = sorted(bal, key=lambda k: (owed[k], -apr[k]))
        else:
            order = sorted(bal, key=lambda k: (-apr[k], -owed[k]))
        for k in order:
            if left <= 0:
                break
            extra = min(left, owed[k] - pay[k])
            pay[k] += extra
            left -= extra
        for k in list(bal):
            end = round(owed[k] - pay[k], 2)
            rows.append({"month": month, "card": k, "start_balance": round(bal[k], 2),
                         "interest": interest[k], "payment": round(pay[k], 2), "end_balance": max(end, 0.0)})
            total_interest += interest[k]
            total_paid += pay[k]
            if end <= 0.005:
                del bal[k]
            else:
                bal[k] = end
        if sum(interest.values()) >= monthly_payment:
            return PayoffResult(month, round(total_interest, 2), round(total_paid, 2), rows, False)

    return PayoffResult(month, round(total_interest, 2), round(total_paid, 2), rows, not bal)


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    return date(d.year + y, m + 1, min(d.day, calendar.monthrange(d.year + y, m + 1)[1]))
