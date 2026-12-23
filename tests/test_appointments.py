from datetime import date

from core import appointments as ap

TODAY = date(2026, 12, 18)
APPTS = [
    {"id": 1, "day": "2026-12-19", "time": "15:30", "title": "Dentist", "place": "Clinic", "notes": ""},
    {"id": 2, "day": "2026-12-19", "time": None, "title": "Pick up parcel", "place": "", "notes": ""},
    {"id": 3, "day": "2026-12-25", "time": "09:00", "title": "Brunch", "place": "", "notes": ""},
    {"id": 4, "day": "2026-12-10", "time": "09:00", "title": "Old one", "place": "", "notes": ""},
]


def test_reminder_shows_the_day_before_only():
    assert [a["title"] for a in ap.reminders_for(APPTS, TODAY)] == ["Pick up parcel", "Dentist"]
    assert ap.reminders_for(APPTS, date(2026, 12, 20)) == []


def test_upcoming_skips_past_and_is_sorted():
    assert [a["id"] for a in ap.upcoming(APPTS, TODAY)] == [2, 1, 3]


def test_friendly_text():
    assert ap.when(APPTS[0]) == "3:30 PM"
    assert ap.when(APPTS[1]) == "All day"
    assert ap.days_away(APPTS[2], TODAY) == "In 7 days"


def test_calendar_file_has_day_before_alert():
    ics = ap.to_ics(APPTS[0])
    assert "DTSTART:20261219T153000" in ics and "TRIGGER:-P1D" in ics and "LOCATION:Clinic" in ics
    assert "TRIGGER:-PT15H" in ap.to_ics(APPTS[1])
