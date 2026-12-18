import json
from datetime import date
from pathlib import Path

from core.planner import Config, fmt, plan_day, plan_week

PROFILE = json.loads((Path(__file__).parent.parent / "data" / "sample" / "profile.json").read_text())
MONDAY = date(2026, 12, 14)


def cfg(overrides=None):
    return Config(PROFILE["settings"], PROFILE["names"], PROFILE["day_job_hours"], PROFILE["usual_week"],
                  overrides or {})


def test_weekday_without_shift_has_live_class_and_full_sleep():
    p = plan_day(MONDAY, cfg())
    assert fmt(p.wake) == "6:30 AM"
    assert any(b.kind == "class" for b in p.blocks)
    assert p.sleep == 450


def test_shift_day_misses_class_and_gets_a_recording_later():
    week = plan_week(MONDAY, cfg())
    wed = week[2]
    assert wed.misses_class
    assert any(b.kind == "recording" and "Wednesday" in b.label for p in week[3:] for b in p.blocks)


def test_unknown_weekend_shift_warns():
    sat = plan_day(date(2026, 12, 19), cfg())
    assert any("time for this day" in w for w in sat.warnings)


def test_one_off_change_is_used():
    p = plan_day(MONDAY, cfg({"2026-12-14": {"day_job": False, "shift": ["10:00", "18:00"]}}))
    assert p.edited
    assert not any(b.kind == "day_job" for b in p.blocks)
    assert any(b.kind == "shift" for b in p.blocks)


def test_friday_shift_means_later_bedtime_before_weekend():
    fri = plan_day(date(2026, 12, 18), cfg())
    assert fmt(fri.bed) == "12:00 AM"
