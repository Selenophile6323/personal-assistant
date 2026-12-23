"""Saving and loading data with SQLite.

All of the things you log or edit in the app (water, expenses, budget changes,
shift changes and so on) are saved in one small database file. The first time
the app runs, it fills that database from a starting profile (a JSON file).

Which profile is used:
  * data/personal/profile.json  if it exists (your real numbers, kept off GitHub)
  * data/sample/profile.json    otherwise (made-up numbers, safe to share)
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
PERSONAL_PROFILE = DATA_DIR / "personal" / "profile.json"
SAMPLE_PROFILE = DATA_DIR / "sample" / "profile.json"


def profile_path() -> Path:
    if os.environ.get("ASSISTANT_USE_SAMPLE") != "1" and PERSONAL_PROFILE.exists():
        return PERSONAL_PROFILE
    return SAMPLE_PROFILE


def db_path() -> Path:
    if os.environ.get("ASSISTANT_DB"):
        return Path(os.environ["ASSISTANT_DB"])
    name = "assistant.db" if profile_path() == PERSONAL_PROFILE else "assistant-sample.db"
    return DATA_DIR / name


SCHEMA = """
CREATE TABLE IF NOT EXISTS kv            (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS water         (day TEXT PRIMARY KEY, glasses INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS checklist     (day TEXT NOT NULL, item TEXT NOT NULL, PRIMARY KEY (day, item));
CREATE TABLE IF NOT EXISTS gratitude     (day TEXT NOT NULL, slot INTEGER NOT NULL, text TEXT NOT NULL,
                                          PRIMARY KEY (day, slot));
CREATE TABLE IF NOT EXISTS day_overrides (day TEXT PRIMARY KEY, spec TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS expenses      (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL,
                                          category TEXT NOT NULL, description TEXT, amount REAL NOT NULL,
                                          method TEXT);
CREATE TABLE IF NOT EXISTS deposits      (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL,
                                          source TEXT NOT NULL, amount REAL NOT NULL);
CREATE TABLE IF NOT EXISTS balance_history (day TEXT PRIMARY KEY, total REAL NOT NULL);
CREATE TABLE IF NOT EXISTS appointments  (id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL, time TEXT,
                                          title TEXT NOT NULL, place TEXT, notes TEXT);
"""

# Profile sections that are saved as editable JSON in the kv table.
KV_SECTIONS = ["profile_name", "is_sample", "currency", "settings", "reminders", "names",
               "day_job_hours", "usual_week"]
FIN_SECTIONS = ["take_home", "take_home_is_estimate", "income", "per_paycheck", "payday_notes",
                "no_transfer_days", "budget", "bills", "cards", "monthly_card_payment", "spreadsheet_plan"]


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    if con.execute("SELECT 1 FROM kv WHERE key='seeded'").fetchone() is None:
        _seed(con)
    return con


def _seed(con: sqlite3.Connection) -> None:
    prof = json.loads(profile_path().read_text())
    fin = prof["finance"]
    for k in KV_SECTIONS:
        con.execute("INSERT OR REPLACE INTO kv VALUES (?, ?)", (k, json.dumps(prof[k])))
    for k in FIN_SECTIONS:
        con.execute("INSERT OR REPLACE INTO kv VALUES (?, ?)", (k, json.dumps(fin[k])))
    for day, n in prof.get("water_log", {}).items():
        con.execute("INSERT OR REPLACE INTO water VALUES (?, ?)", (day, n))
    for e in fin.get("sample_expenses", []):
        con.execute("INSERT INTO expenses (day, category, description, amount, method) VALUES (?,?,?,?,?)",
                    (e["day"], e["category"], e["description"], e["amount"], e["method"]))
    for a in prof.get("appointments", []):
        add_appointment_to(con, a)
    total = sum(c["balance"] for c in fin["cards"])
    con.execute("INSERT OR REPLACE INTO balance_history VALUES (?, ?)", (date.today().isoformat(), total))
    con.execute("INSERT INTO kv VALUES ('seeded', 'true')")
    con.commit()


def reset() -> None:
    """Delete everything that was logged and start again from the profile."""
    path = db_path()
    if path.exists():
        path.unlink()


# ---- simple key/value settings -------------------------------------------------

def get(key: str, default=None):
    with closing(connect()) as con:
        row = con.execute("SELECT value FROM kv WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def put(key: str, value) -> None:
    with closing(connect()) as con:
        con.execute("INSERT OR REPLACE INTO kv VALUES (?, ?)", (key, json.dumps(value)))
        con.commit()


# ---- water -------------------------------------------------------------------

def water(day: str) -> int:
    with closing(connect()) as con:
        row = con.execute("SELECT glasses FROM water WHERE day=?", (day,)).fetchone()
    return row["glasses"] if row else 0


def set_water(day: str, glasses: int) -> None:
    with closing(connect()) as con:
        con.execute("INSERT OR REPLACE INTO water VALUES (?, ?)", (day, max(0, glasses)))
        con.commit()


def water_history(start: str, end: str) -> dict[str, int]:
    with closing(connect()) as con:
        rows = con.execute("SELECT day, glasses FROM water WHERE day BETWEEN ? AND ?", (start, end)).fetchall()
    return {r["day"]: r["glasses"] for r in rows}


# ---- checklist and gratitude -------------------------------------------------

def done_items(day: str) -> set[str]:
    with closing(connect()) as con:
        rows = con.execute("SELECT item FROM checklist WHERE day=?", (day,)).fetchall()
    return {r["item"] for r in rows}


def set_done(day: str, item: str, done: bool) -> None:
    with closing(connect()) as con:
        if done:
            con.execute("INSERT OR IGNORE INTO checklist VALUES (?, ?)", (day, item))
        else:
            con.execute("DELETE FROM checklist WHERE day=? AND item=?", (day, item))
        con.commit()


def gratitude(day: str) -> list[str]:
    with closing(connect()) as con:
        rows = con.execute("SELECT slot, text FROM gratitude WHERE day=?", (day,)).fetchall()
    out = ["", "", ""]
    for r in rows:
        out[r["slot"]] = r["text"]
    return out


def set_gratitude(day: str, slot: int, text: str) -> None:
    with closing(connect()) as con:
        con.execute("INSERT OR REPLACE INTO gratitude VALUES (?, ?, ?)", (day, slot, text))
        con.commit()


# ---- one-off changes to a day's plan -----------------------------------------

def day_override(day: str) -> dict | None:
    with closing(connect()) as con:
        row = con.execute("SELECT spec FROM day_overrides WHERE day=?", (day,)).fetchone()
    return json.loads(row["spec"]) if row else None


def all_overrides() -> dict[str, dict]:
    with closing(connect()) as con:
        rows = con.execute("SELECT day, spec FROM day_overrides").fetchall()
    return {r["day"]: json.loads(r["spec"]) for r in rows}


def set_day_override(day: str, spec: dict | None) -> None:
    with closing(connect()) as con:
        if spec is None:
            con.execute("DELETE FROM day_overrides WHERE day=?", (day,))
        else:
            con.execute("INSERT OR REPLACE INTO day_overrides VALUES (?, ?)", (day, json.dumps(spec)))
        con.commit()


# ---- money logs ----------------------------------------------------------------

def rows(table: str, start: str | None = None, end: str | None = None) -> list[dict]:
    assert table in {"expenses", "deposits", "balance_history"}
    sql = f"SELECT * FROM {table}"
    args: tuple = ()
    if start and end:
        sql += " WHERE day BETWEEN ? AND ?"
        args = (start, end)
    sql += " ORDER BY day"
    with closing(connect()) as con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def add_expense(day: str, category: str, description: str, amount: float, method: str) -> None:
    with closing(connect()) as con:
        con.execute("INSERT INTO expenses (day, category, description, amount, method) VALUES (?,?,?,?,?)",
                    (day, category, description, amount, method))
        con.commit()


def add_deposit(day: str, source: str, amount: float) -> None:
    with closing(connect()) as con:
        con.execute("INSERT INTO deposits (day, source, amount) VALUES (?,?,?)", (day, source, amount))
        con.commit()


def delete_row(table: str, row_id: int) -> None:
    assert table in {"expenses", "deposits"}
    with closing(connect()) as con:
        con.execute(f"DELETE FROM {table} WHERE id=?", (row_id,))
        con.commit()


def record_balance(day: str, total: float) -> None:
    with closing(connect()) as con:
        con.execute("INSERT OR REPLACE INTO balance_history VALUES (?, ?)", (day, total))
        con.commit()


# ---- appointments ----------------------------------------------------------------

def appointments() -> list[dict]:
    with closing(connect()) as con:
        return [dict(r) for r in con.execute("SELECT * FROM appointments ORDER BY day, time").fetchall()]


def add_appointment_to(con: sqlite3.Connection, a: dict) -> None:
    con.execute("INSERT INTO appointments (day, time, title, place, notes) VALUES (?,?,?,?,?)",
                (a["day"], a.get("time") or None, a["title"], a.get("place", ""), a.get("notes", "")))


def add_appointment(a: dict) -> None:
    with closing(connect()) as con:
        add_appointment_to(con, a)
        con.commit()


def delete_appointment(appt_id: int) -> None:
    with closing(connect()) as con:
        con.execute("DELETE FROM appointments WHERE id=?", (appt_id,))
        con.commit()


def export_all() -> dict:
    """Everything in the database, as plain JSON (for the backup download)."""
    with closing(connect()) as con:
        out = {"settings": {r["key"]: json.loads(r["value"]) for r in con.execute("SELECT * FROM kv")}}
        for t in ["water", "checklist", "gratitude", "day_overrides", "expenses", "deposits", "balance_history",
                  "appointments"]:
            out[t] = [dict(r) for r in con.execute(f"SELECT * FROM {t}")]
    return out
