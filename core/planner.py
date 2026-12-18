"""Builds the plan for a day or a week from your jobs, class and settings.

Times are counted in minutes after midnight (7:00 AM = 420). A time past
midnight keeps counting up, so 12:30 AM the next night is 1470.

This file has no Streamlit code in it, so it can be tested on its own
(see tests/test_planner.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

# Every block has a kind; kinds are grouped for colours and charts.
GROUPS = {
    "day_job": "Day job", "shift": "Evening shift", "class": "Class", "recording": "Class",
    "travel": "Travel", "meal": "Meals", "ready": "Personal", "cook": "Personal",
    "wind": "Personal", "free": "Free time", "sleep": "Sleep",
}


def to_min(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def to_hhmm(minutes: int) -> str:
    minutes %= 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def fmt(minutes: int) -> str:
    """420 -> '7:00 AM'."""
    minutes %= 1440
    h, m = divmod(minutes, 60)
    suffix = "AM" if h < 12 else "PM"
    return f"{(h % 12) or 12}:{m:02d} {suffix}"


def dur(minutes: int) -> str:
    h, m = divmod(int(minutes), 60)
    return f"{h}h {m:02d}m" if m else f"{h}h"


@dataclass
class Block:
    start: int
    end: int
    kind: str
    label: str

    @property
    def key(self) -> str:
        return f"{self.start}-{self.kind}"


@dataclass
class DayPlan:
    day: date
    spec: dict
    wake: int
    leave: int | None
    blocks: list[Block]
    warnings: list[str]
    notes: list[str]
    bed: int
    next_wake: int
    sleep: int
    misses_class: bool
    gaps: list[list[int]] = field(default_factory=list)
    edited: bool = False

    def timeline(self) -> list[Block]:
        """The day's blocks plus the night's sleep, in time order."""
        night = Block(self.bed, self.next_wake, "sleep", f"Sleep, alarm at {fmt(self.next_wake)}")
        return sorted(self.blocks + [night], key=lambda b: (b.start, b.kind == "meal"))


@dataclass
class Config:
    """The settings the planner needs, read from the saved profile."""
    settings: dict
    names: dict
    day_job_hours: dict
    usual_week: list[dict]
    overrides: dict[str, dict] = field(default_factory=dict)

    @property
    def sleep_min(self) -> int:
        return round(float(self.settings["sleep_hours"]) * 60)

    def spec(self, d: date) -> dict:
        """What the day looks like: day job yes/no and its hours, and the shift."""
        base = self.overrides.get(d.isoformat()) or self.usual_week[d.weekday()]
        sp = {"day_job": bool(base.get("day_job")),
              "dj_start": to_min(base.get("dj_start") or self.day_job_hours["start"]),
              "dj_end": to_min(base.get("dj_end") or self.day_job_hours["end"])}
        shift = base.get("shift")
        sp["shift"] = [to_min(shift[0]), to_min(shift[1])] if isinstance(shift, list) else shift
        return sp


def wake_time(sp: dict, cfg: Config) -> int:
    s = cfg.settings
    if sp["day_job"]:
        return sp["dj_start"] - int(s["wake_before_day_job_min"])
    if isinstance(sp["shift"], list):
        return max(300, min(450, sp["shift"][0] - int(s["travel_to_min"]) - 90))
    return 450


def plan_day(d: date, cfg: Config) -> DayPlan:
    s, n = cfg.settings, cfg.names
    sp = cfg.spec(d)
    W = wake_time(sp, cfg)
    B: list[Block] = []
    warn: list[str] = []
    note: list[str] = []
    add = lambda a, b, k, t: B.append(Block(a, b, k, t))  # noqa: E731

    dj_s, dj_e = sp["dj_start"], sp["dj_end"]
    sk = sp["shift"] if isinstance(sp["shift"], list) else None
    travel_to, travel_home = int(s["travel_to_min"]), int(s["travel_home_min"])
    L = sk[0] - travel_to if sk else None
    H = sk[1] + travel_home if sk else None
    late = bool(sk and sk[0] <= 1080 and sk[1] >= 1170)

    if sp["day_job"]:
        add(W, W + 20, "ready", "Wake up, water, get ready")
        add(W + 20, dj_s - 5, "meal", "Breakfast before logging in")
        add(dj_s, dj_e, "day_job", f"{n['day_job']} ({n['day_job_where']})")
        if 660 >= dj_s and 690 <= dj_e:
            add(660, 690, "meal", "Lunch on your 30-min break")
        if 810 >= dj_s and 825 <= dj_e:
            add(810, 825, "meal", "Filling snack on your 1:30 break (no break on shift later)"
                if late else "Snack and water on your 1:30 break")
        note.append("Use your 15-min breaks to step away from the screen: water, stretch, a short walk.")
    else:
        add(W, W + 30, "ready", "Wake up, water, get ready")
        add(W + 30, W + 55, "meal", "Breakfast")

    if sk:
        add(L, sk[0], "travel", f"Travel to {n['shift']}")
        add(sk[0], sk[1], "shift", f"{n['shift']} shift")
        add(sk[1], H, "travel", "Travel home")
        if sp["day_job"] and L < dj_e:
            warn.append(f"Travel to {n['shift']} overlaps your {n['day_job']} hours. Check these times.")
        elif sp["day_job"] and L - dj_e < 45:
            warn.append(f"Only {L - dj_e} min between logging off and leaving for {n['shift']}. "
                        "Pack your bag and dinner on your lunch break.")
    if sp["shift"] == "tbd":
        warn.append(f"Add your {n['shift']} time for this day (Schedule page) so the plan can work around it.")

    if not sp["day_job"]:
        if sk and sk[0] <= 750 and sk[1] >= 810:
            add(L - 40, L - 10, "meal", "Proper lunch before you leave (no break on shift)")
            add(H + 5, H + 30, "meal", "Late lunch or snack when you get home")
        elif sk and L < 780 and H > 750:
            add(L - 40, L - 10, "meal", "Lunch before you leave")
        else:
            add(750, 780, "meal", "Lunch")

    if late:
        add(L, L + 30, "meal", "Early dinner on the way: eat your packed meal while you travel")
        add(H + 5, H + 20, "meal", "Light snack if hungry (small, it's close to bedtime)")
        note.append(f"No break at {n['shift']}: keep water and something quick to eat in your locker.")
    elif sk and 1080 < H < 1290:
        add(H + 10, H + 40, "meal", "Dinner")
    elif sk and sk[0] >= 1110:
        add(L - 40, L - 10, "meal", "Dinner before you leave")
    else:
        add(1110, 1140, "meal", "Dinner")

    c_s = to_min(s["class_start"])
    c_e = c_s + int(s["class_min"])
    misses = bool(sk and c_s < H and c_e > L)
    if not misses:
        add(c_s, c_e, "class", f"{n['class']} (live)")

    if sp["day_job"] and not sk and sp["shift"] != "tbd":
        add(dj_e + 60, dj_e + 150, "cook", "Cook and prep meals for the busy days")

    last_end = max(b.end for b in B if b.kind != "meal")
    next_wake = wake_time(cfg.spec(d + timedelta(days=1)), cfg) + 1440
    bed = max(next_wake - cfg.sleep_min, last_end + 30)
    add(bed - 30, bed, "wind", "Wind down: shower, screens off")
    sleep = next_wake - bed
    if sleep < cfg.sleep_min - 10:
        warn.append(f"Short night: {dur(sleep)} of sleep. Go straight to the wind-down when you get in.")

    # Free gaps of 75+ minutes (meals inside other blocks don't count as busy).
    busy = sorted((b for b in B if b.kind != "meal" or not any(
        o is not b and o.kind != "meal" and b.start >= o.start and b.end <= o.end for o in B)),
        key=lambda b: b.start)
    gaps, cur = [], W + 60
    for b in busy:
        if b.start - cur >= 75:
            gaps.append([cur, b.start])
        cur = max(cur, b.end)

    return DayPlan(d, sp, W, L, B, warn, note, bed, next_wake, sleep, misses,
                   [g for g in gaps if g[1] <= bed - 30], d.isoformat() in cfg.overrides)


def plan_week(monday: date, cfg: Config) -> list[DayPlan]:
    """Seven day plans. A class missed for a shift gets a recording slot later in the week."""
    P = [plan_day(monday + timedelta(days=i), cfg) for i in range(7)]
    class_len = int(cfg.settings["class_min"])
    for i, p in enumerate(P):
        if not p.misses_class:
            continue
        placed = None
        later = sorted(range(i + 1, 7), key=lambda j: (sum(b.kind == "recording" for b in P[j].blocks), j))
        for j in later:
            if placed:
                break
            for g in P[j].gaps:
                if g[1] - g[0] >= class_len + 15:
                    P[j].blocks.append(Block(g[0], g[0] + class_len, "recording",
                                             f"Watch {DAY_NAMES[i]}'s class recording"))
                    g[0] += class_len + 15
                    placed = DAY_NAMES[j]
                    break
        p.notes.append(f"You'll be at {cfg.names['shift']} during class, so watch the recording on {placed}."
                       if placed else
                       f"You'll be at {cfg.names['shift']} during class. No free hour left this week, "
                       "so catch up on the recording early next week.")
    for p in P:
        for g in p.gaps:
            if g[1] - g[0] >= 75:
                p.blocks.append(Block(g[0], g[1], "free", "Free: chores, cooking or rest"))
    return P


def reminders(p: DayPlan, on: dict, water_every: int) -> list[tuple[int, str]]:
    """Today's nudges as (minute, text)."""
    r: list[tuple[int, str]] = []
    if on.get("wake_up"):
        r.append((p.wake, "Time to get up"))
    if on.get("meals"):
        r += [(b.start, b.label) for b in p.blocks if b.kind == "meal"]
    if on.get("water"):
        r += [(t, "Drink a glass of water") for t in range(p.wake + water_every, p.bed - 59, water_every)]
    if on.get("shift_prep") and p.leave is not None:
        if p.spec["day_job"]:
            r.append((675, "Pack your bag and dinner now"))
        r.append((p.leave - 10, "Leave in 10 min"))
    if on.get("class"):
        r += [(b.start - 10, "Class starts in 10 min") for b in p.blocks if b.kind == "class"]
    if on.get("bedtime"):
        r += [(p.bed - 30, "Start winding down: shower, screens off"), (p.bed, "Bedtime")]
    return sorted(r)


def now_and_next(p: DayPlan, minute: int) -> tuple[Block | None, Block | None]:
    """What's on at this minute, and what comes next (meals count as their own thing)."""
    tl = [b for b in p.timeline() if b.kind != "free"]
    current = [b for b in tl if b.start <= minute < b.end]
    # Prefer the shortest current block, so 'Lunch' shows over 'Day job'.
    now = min(current, key=lambda b: b.end - b.start) if current else None
    upcoming = [b for b in tl if b.start > minute]
    return now, (upcoming[0] if upcoming else None)
