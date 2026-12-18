from datetime import date

from core.money import bill_dates, gross_per_month, payoff, paydays


CARDS = [{"name": "Big card", "balance": 4000, "apr": 21.99}, {"name": "Small card", "balance": 350, "apr": 21.99}]


def test_payoff_matches_the_spreadsheet_plan():
    r = payoff(CARDS, 726.85)
    assert r.finished
    assert r.months == 7
    assert abs(r.total_interest - 301.21) < 0.05   # spreadsheet rounds once a month, we round per card


def test_payment_below_interest_never_finishes():
    assert not payoff([{"name": "A", "balance": 10000, "apr": 24}], 150).finished


def test_snowball_clears_smallest_card_first():
    cards = [{"name": "Big", "balance": 3000, "apr": 25}, {"name": "Small", "balance": 300, "apr": 10}]
    first_cleared = lambda strategy: next(x["card"] for x in payoff(cards, 500, strategy).rows if x["end_balance"] == 0)
    assert first_cleared("snowball") == "Small"
    assert payoff(cards, 500, "avalanche").total_interest < payoff(cards, 500, "snowball").total_interest


def test_gross_per_month():
    assert gross_per_month(19.35, 40) == 3354.00


def test_paydays_alternate_every_week():
    income = [{"source": "A", "first_payday": "2026-12-04", "every_days": 14},
              {"source": "B", "first_payday": "2026-12-11", "every_days": 14}]
    p = paydays(income, date(2026, 12, 15), 4)
    assert [(x["date"].isoformat(), x["from"]) for x in p] == [
        ("2026-12-18", "A"), ("2026-12-25", "B"), ("2027-01-01", "A"), ("2027-01-08", "B")]


def test_bill_due_on_31st_moves_to_end_of_short_month():
    out = bill_dates([{"bill": "Rent", "amount": 1, "due_day": 31}, {"bill": "No day", "amount": 1, "due_day": None}],
                     date(2027, 2, 1), 30)
    assert [(b["bill"], b["date"]) for b in out] == [("Rent", date(2027, 2, 28))]
