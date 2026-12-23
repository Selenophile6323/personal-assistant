"""Two laptops' worth of data sharing one pretend online copy (no internet needed)."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from core import store, sync


class PretendCloud:
    def __init__(self):
        self.rows, self.clock = {}, datetime(2026, 12, 22, tzinfo=timezone.utc)

    def fetch(self, cursor):
        since = datetime.fromisoformat(cursor) - timedelta(minutes=2) if cursor else datetime.min.replace(tzinfo=timezone.utc)
        return sorted((r for r in self.rows.values() if datetime.fromisoformat(r["updated_at"]) >= since),
                      key=lambda r: r["updated_at"])

    def send(self, _user, changes):
        for (c, k), v in changes.items():
            self.clock += timedelta(seconds=1)
            self.rows[c, k] = {"collection": c, "key": k, "value": json.loads(json.dumps(v)), "deleted": v is None,
                               "updated_at": self.clock.isoformat()}

    def phone_writes(self, collection, key, value):
        self.send("me", {(collection, key): value})


@pytest.fixture
def cloud(monkeypatch, tmp_path):
    c = PretendCloud()
    monkeypatch.setenv("ASSISTANT_USE_SAMPLE", "1")
    monkeypatch.setenv("ASSISTANT_DB", str(tmp_path / "one.db"))
    monkeypatch.setattr(sync, "SESSION_FILE", tmp_path / "session.json")
    sync.SESSION_FILE.write_text(json.dumps({"access": "x", "refresh": "x", "user_id": "me", "email": "me@example.com",
                                             "expires": 9e12}))
    monkeypatch.setattr(sync, "_fetch", c.fetch)
    monkeypatch.setattr(sync, "_send", c.send)
    return c


def test_first_sync_uploads_everything_and_loses_nothing(cloud):
    store.set_water("2026-12-22", 5)
    before = store.export_all()
    assert sync.sync() is False
    after = store.export_all()
    for table in ("water", "checklist", "gratitude", "day_overrides", "balance_history", "settings"):
        assert after[table] == before[table]
    assert [{k: v for k, v in e.items() if k != "uid"} for e in after["expenses"]] == before["expenses"]
    assert cloud.rows["water", "2026-12-22"]["value"] == 5
    assert not any(k in sync.NOT_SHARED for _, k in cloud.rows)
    assert not sync.has_changes()


def test_phone_changes_arrive_and_deletes_travel_both_ways(cloud):
    sync.sync()
    cloud.phone_writes("water", "2026-12-23", 3)
    cloud.phone_writes("expenses", "from-phone", {"day": "2026-12-23", "category": "Groceries", "description": "Milk",
                                                  "amount": 4.5, "method": "Debit"})
    assert sync.sync() is True
    assert store.water("2026-12-23") == 3
    milk = next(e for e in store.rows("expenses") if e["description"] == "Milk")
    store.delete_row("expenses", milk["id"])
    sync.sync()
    assert cloud.rows["expenses", "from-phone"]["deleted"]
    cloud.phone_writes("water", "2026-12-23", None)
    sync.sync()
    assert store.water("2026-12-23") == 0


def test_a_change_made_here_is_not_overwritten_by_an_older_one(cloud):
    sync.sync()
    cloud.phone_writes("water", "2026-12-23", 3)
    store.set_water("2026-12-23", 6)          # changed here before the phone's change was fetched
    sync.sync()
    assert store.water("2026-12-23") == 6 and cloud.rows["water", "2026-12-23"]["value"] == 6


def test_edits_right_after_the_first_sync_are_kept(cloud):
    sync.sync()
    store.set_water("2026-12-16", 11)
    sync.sync()
    assert store.water("2026-12-16") == 11


def test_a_second_device_gets_the_shared_data(cloud, monkeypatch, tmp_path):
    store.put("take_home", 1234)
    sync.sync()
    monkeypatch.setenv("ASSISTANT_DB", str(tmp_path / "two.db"))
    store.set_water("2026-12-01", 9)          # only on the second one
    sync.sync()
    assert store.get("take_home") == 1234
    assert cloud.rows["water", "2026-12-01"]["value"] == 9


def test_blank_cells_become_valid_json(cloud):
    store.put("bills", [{"bill": "Phone", "amount": float("nan"), "due_day": None}])
    sync.sync()
    assert cloud.rows["kv", "bills"]["value"][0]["amount"] is None
