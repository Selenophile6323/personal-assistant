"""Shares this laptop's data with the phone app, through a private online copy (Supabase).

The app still saves everything in SQLite on this computer, exactly as before. This file:
  1. turns the SQLite tables into simple records, like ("water", "2026-12-22") -> 6
  2. remembers what they looked like after the last sync (the sync_base table)
  3. compares: what changed here is sent, what changed on the phone is fetched

No Streamlit code here, so it is tested on its own (tests/test_sync.py).
Settings for the connection are in data/personal/cloud.json, which is never put on GitHub.
"""

from __future__ import annotations

import json
import math
import os
import time
import uuid
from contextlib import closing
from datetime import datetime, timedelta

import requests

from core import store

CLOUD_FILE = store.DATA_DIR / "personal" / "cloud.json"        # {"url": ..., "key": ...}
SESSION_FILE = store.DATA_DIR / "personal" / "session.json"    # the sign-in pass, never the password
TABLE = "/rest/v1/assistant_records"
PAGE = 1000
NOT_SHARED = {"seeded", "is_sample"}                           # kv rows that only matter on this laptop
WITH_ID = {"expenses": ["day", "category", "description", "amount", "method"],
           "deposits": ["day", "source", "amount"],
           "appointments": ["day", "time", "title", "place", "notes"]}
BY_DAY = {"water": "glasses", "balance_history": "total"}


class SignedOut(Exception):
    """The sign-in has run out or was cancelled, so the person has to sign in again."""


class CloudError(Exception):
    """The online copy couldn't be reached, or refused the request."""

    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


# ---- SQLite tables <-> records ----------------------------------------------------------

def prepare(con) -> None:
    """Add what syncing needs. Existing rows are kept; each just gets a permanent id."""
    con.execute("CREATE TABLE IF NOT EXISTS sync_base (collection TEXT, key TEXT, value TEXT NOT NULL, "
                "PRIMARY KEY (collection, key))")
    con.execute("CREATE TABLE IF NOT EXISTS sync_state (key TEXT PRIMARY KEY, value TEXT)")
    for table in WITH_ID:
        if "uid" not in [c["name"] for c in con.execute(f"PRAGMA table_info({table})")]:
            con.execute(f"ALTER TABLE {table} ADD COLUMN uid TEXT")
        for row in con.execute(f"SELECT id FROM {table} WHERE uid IS NULL").fetchall():
            con.execute(f"UPDATE {table} SET uid=? WHERE id=?", (str(uuid.uuid4()), row["id"]))


def _clean(v):
    """Blank table cells arrive as NaN, which isn't valid JSON."""
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    return [_clean(x) for x in v] if isinstance(v, list) else v


def local_records(con) -> dict[tuple[str, str], object]:
    out = {}
    for r in con.execute("SELECT key, value FROM kv"):
        if r["key"] not in NOT_SHARED:
            out["kv", r["key"]] = _clean(json.loads(r["value"]))
    for table, field in BY_DAY.items():
        for r in con.execute(f"SELECT day, {field} AS v FROM {table}"):
            out[table, r["day"]] = r["v"]
    for r in con.execute("SELECT day, spec FROM day_overrides"):
        out["day_overrides", r["day"]] = json.loads(r["spec"])
    for r in con.execute("SELECT day, item FROM checklist"):
        out["checklist", f"{r['day']}|{r['item']}"] = True
    for r in con.execute("SELECT day, slot, text FROM gratitude WHERE text <> ''"):
        out["gratitude", f"{r['day']}|{r['slot']}"] = r["text"]
    for table, fields in WITH_ID.items():
        for r in con.execute(f"SELECT * FROM {table}"):
            out[table, r["uid"]] = {f: r[f] for f in fields}
    return out


def apply_record(con, collection: str, key: str, value) -> None:
    """Write one record that came from the phone. A value of None deletes it."""
    if collection == "kv":
        if key in NOT_SHARED:
            return
        if value is None:
            con.execute("DELETE FROM kv WHERE key=?", (key,))
        else:
            con.execute("INSERT OR REPLACE INTO kv VALUES (?, ?)", (key, json.dumps(value)))
    elif collection in BY_DAY or collection == "day_overrides":
        con.execute(f"DELETE FROM {collection} WHERE day=?", (key,))
        if value is not None:
            con.execute(f"INSERT INTO {collection} VALUES (?, ?)",
                        (key, json.dumps(value) if collection == "day_overrides" else value))
    elif collection in ("checklist", "gratitude"):
        day, second = key.split("|", 1)
        column = "item" if collection == "checklist" else "slot"
        con.execute(f"DELETE FROM {collection} WHERE day=? AND {column}=?", (day, second))
        if value is not None and collection == "checklist":
            con.execute("INSERT INTO checklist VALUES (?, ?)", (day, second))
        elif value is not None:
            con.execute("INSERT INTO gratitude VALUES (?, ?, ?)", (day, int(second), value))
    elif collection in WITH_ID:
        fields = WITH_ID[collection]
        if value is None:
            con.execute(f"DELETE FROM {collection} WHERE uid=?", (key,))
            return
        values = [value.get(f) for f in fields]
        done = con.execute(f"UPDATE {collection} SET {', '.join(f'{f}=?' for f in fields)} WHERE uid=?",
                           (*values, key))
        if done.rowcount == 0:
            con.execute(f"INSERT INTO {collection} ({', '.join(fields)}, uid) "
                        f"VALUES ({', '.join('?' * (len(fields) + 1))})", (*values, key))


# ---- signing in ----------------------------------------------------------------------------

def _read(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def configured() -> bool:
    """True on the private copy with real data. The public demo never syncs."""
    return bool(_read(CLOUD_FILE)) and store.get("is_sample") is False


def signed_in_as() -> str | None:
    s = _read(SESSION_FILE)
    return s["email"] if s else None


def _save_session(data: dict) -> None:
    text = json.dumps({"access": data["access_token"], "refresh": data["refresh_token"],
                       "user_id": data["user"]["id"], "email": data["user"]["email"],
                       "expires": time.time() + data["expires_in"]})
    tmp = SESSION_FILE.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, SESSION_FILE)


def _request(method: str, path: str, token: str | None = None, **kwargs):
    cloud = _read(CLOUD_FILE)
    headers = {"apikey": cloud["key"], **kwargs.pop("headers", {})}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        res = requests.request(method, cloud["url"].rstrip("/") + path, headers=headers, timeout=8, **kwargs)
    except requests.RequestException as e:
        raise CloudError("No connection to the online copy.") from e
    if not res.ok:
        raise CloudError(f"The online copy answered with error {res.status_code}.", res.status_code)
    return res.json() if res.content else None


def sign_in(email: str, password: str) -> None:
    try:
        _save_session(_request("POST", "/auth/v1/token?grant_type=password",
                               json={"email": email, "password": password}))
    except CloudError as e:
        raise CloudError("That email and password don't match." if e.status == 400 else str(e), e.status) from e


def sign_out() -> None:
    """Stop sharing on this laptop. Everything stays saved here."""
    SESSION_FILE.unlink(missing_ok=True)


def _token(force: bool = False) -> str:
    s = _read(SESSION_FILE)
    if not s:
        raise SignedOut("Please sign in.")
    if force or s["expires"] < time.time() + 60:
        try:
            _save_session(_request("POST", "/auth/v1/token?grant_type=refresh_token",
                                   json={"refresh_token": s["refresh"]}))
        except CloudError as e:
            if 400 <= e.status < 500 and e.status != 429:
                raise SignedOut("Please sign in again.") from e
            raise
        s = _read(SESSION_FILE)
    return s["access"]


def _authed(method: str, path: str, **kwargs):
    try:
        return _request(method, path, _token(), **kwargs)
    except CloudError as e:
        if e.status != 401:
            raise
        return _request(method, path, _token(force=True), **kwargs)


# ---- syncing ---------------------------------------------------------------------------------

def _fetch(cursor: str | None) -> list[dict]:
    """Rows changed since the cursor (with a two-minute look back, to be safe)."""
    since = "1970-01-01T00:00:00Z"
    if cursor:
        since = (datetime.fromisoformat(cursor) - timedelta(minutes=2)).isoformat()
    rows = []
    while True:
        page = _authed("GET", TABLE, params={"select": "collection,key,value,deleted,updated_at",
                                             "updated_at": f"gte.{since}", "order": "updated_at.asc", "limit": PAGE})
        rows += page
        if len(page) < PAGE or page[-1]["updated_at"] == since:
            return rows
        since = page[-1]["updated_at"]


def _send(user_id: str, changes: dict) -> None:
    # Settings go last: the phone waits for them, so it never opens on half the data.
    items = sorted(changes.items(), key=lambda x: x[0][0] == "kv")
    for i in range(0, len(items), 500):
        _authed("POST", TABLE + "?on_conflict=user_id,collection,key",
                headers={"Prefer": "resolution=merge-duplicates,return=minimal"},
                json=[{"user_id": user_id, "collection": c, "key": k, "value": v, "deleted": v is None}
                      for (c, k), v in items[i:i + 500]])


def _set_base(con, collection: str, key: str, value) -> None:
    if value is None:
        con.execute("DELETE FROM sync_base WHERE collection=? AND key=?", (collection, key))
    else:
        con.execute("INSERT OR REPLACE INTO sync_base VALUES (?, ?, ?)", (collection, key, json.dumps(value)))


def _load_base(con) -> dict[tuple[str, str], object]:
    return {(r["collection"], r["key"]): json.loads(r["value"]) for r in con.execute("SELECT * FROM sync_base")}


def _changes(local: dict, base: dict) -> dict:
    """What is different here since the last sync. None means it was deleted."""
    out = {rid: v for rid, v in local.items() if base.get(rid) != v}
    out.update({rid: None for rid in base if rid not in local})
    return out


def has_changes() -> bool:
    with closing(store.connect()) as con:
        prepare(con)
        con.commit()
        return bool(_changes(local_records(con), _load_base(con)))


def sync() -> bool:
    """Fetch the phone's changes and send this laptop's. True if anything here changed."""
    token_owner = (_token(), _read(SESSION_FILE)["user_id"])[1]
    with closing(store.connect()) as con:
        prepare(con)
        state = {r["key"]: r["value"] for r in con.execute("SELECT * FROM sync_state")}
        if state.get("owner") != token_owner:          # first sync with this account
            con.execute("DELETE FROM sync_base")
            con.execute("DELETE FROM sync_state")
            con.execute("INSERT INTO sync_state VALUES ('owner', ?)", (token_owner,))
            state = {}
        con.commit()
        first = "linked" not in state

        rows = _fetch(state.get("cursor"))

        # Nothing below waits for the internet until the fetched rows are safely saved.
        con.execute("BEGIN IMMEDIATE")
        local, base = local_records(con), _load_base(con)
        changed = False
        for r in rows:
            rid = (r["collection"], r["key"])
            theirs = None if r["deleted"] else r["value"]
            ours = local.get(rid)
            if ours != theirs:
                # Changed here since the last sync: keep ours, and it is sent below.
                # On the very first sync there is no "since", so the online copy wins.
                if ours != base.get(rid) and not first:
                    continue
                apply_record(con, *rid, theirs)
                changed = True
            _set_base(con, *rid, theirs)
        if rows:
            con.execute("INSERT OR REPLACE INTO sync_state VALUES ('cursor', ?)", (rows[-1]["updated_at"],))
        con.execute("INSERT OR REPLACE INTO sync_state VALUES ('linked', 'yes')")
        con.commit()

        changes = _changes(local_records(con), _load_base(con))
        if changes:
            _send(token_owner, changes)
            for rid, v in changes.items():
                _set_base(con, *rid, v)
            con.commit()
        return changed
