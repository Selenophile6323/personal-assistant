"""Appointments: what's coming up, and the day-before reminder.

This file has no Streamlit code in it, so it is easy to test.
An appointment is a dict like:
    {"id": 1, "day": "2026-12-22", "time": "15:30", "title": "Dentist",
     "place": "Main St clinic", "notes": "Bring insurance card"}
"time" can be empty for an all-day appointment.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone


def when(a: dict) -> str:
    """A friendly time, like '3:30 PM', or 'All day'."""
    if not a.get("time"):
        return "All day"
    t = datetime.strptime(a["time"], "%H:%M")
    return t.strftime("%I:%M %p").lstrip("0")


def upcoming(appts: list[dict], today: date) -> list[dict]:
    """Appointments from today onward, soonest first."""
    keep = [a for a in appts if a["day"] >= today.isoformat()]
    return sorted(keep, key=lambda a: (a["day"], a.get("time") or ""))


def on_day(appts: list[dict], day: date) -> list[dict]:
    return [a for a in upcoming(appts, day) if a["day"] == day.isoformat()]


def reminders_for(appts: list[dict], today: date) -> list[dict]:
    """The day-before reminder: appointments that are tomorrow."""
    return on_day(appts, today + timedelta(days=1))


def days_away(a: dict, today: date) -> str:
    n = (date.fromisoformat(a["day"]) - today).days
    return "Today" if n == 0 else "Tomorrow" if n == 1 else f"In {n} days"


def _esc(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def to_ics(a: dict) -> str:
    """A calendar file for one appointment, with an alert the day before.

    Open it on your phone or computer and it goes into your calendar app,
    which then sends a real notification the day before.
    """
    d = date.fromisoformat(a["day"])
    if a.get("time"):
        start = datetime.combine(d, datetime.strptime(a["time"], "%H:%M").time())
        end = start + timedelta(hours=1)
        dates = [f"DTSTART:{start:%Y%m%dT%H%M%S}", f"DTEND:{end:%Y%m%dT%H%M%S}"]
        trigger = "-P1D"          # 24 hours before it starts
    else:
        dates = [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}"]
        trigger = "-PT15H"        # 9 AM the day before
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Personal assistant//EN", "BEGIN:VEVENT",
        f"UID:appt-{a.get('id', 0)}-{d:%Y%m%d}@personal-assistant",
        f"DTSTAMP:{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}",
        *dates,
        f"SUMMARY:{_esc(a['title'])}",
    ]
    if a.get("place"):
        lines.append(f"LOCATION:{_esc(a['place'])}")
    if a.get("notes"):
        lines.append(f"DESCRIPTION:{_esc(a['notes'])}")
    lines += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:Tomorrow: {_esc(a['title'])}",
              f"TRIGGER:{trigger}", "END:VALARM", "END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"
