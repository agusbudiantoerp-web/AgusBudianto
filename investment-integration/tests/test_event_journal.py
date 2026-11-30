import sqlite3
import pytest

from core.event_journal import append_event, connect, verify_chain


def test_append_and_verify_hash_chain(tmp_path):
    db = connect(tmp_path / "events.sqlite")
    first = append_event(db, event_id="evt-1", actor="reviewer", event_type="mapping.approved",
                         payload={"proposal": "p1"}, occurred_at="2026-11-30T08:00:00+07:00")
    second = append_event(db, event_id="evt-2", actor="reviewer", event_type="mapping.previewed",
                          payload={"rows": 2}, occurred_at="2026-11-30T08:01:00+07:00")
    assert second["previous_hash"] == first["event_hash"]
    assert verify_chain(db)["valid"] is True
    assert verify_chain(db)["checked"] == 2


def test_duplicate_event_id_is_rejected_atomically():
    db = connect(":memory:")
    append_event(db, event_id="same", actor="a", event_type="x", payload={})
    with pytest.raises(sqlite3.IntegrityError):
        append_event(db, event_id="same", actor="a", event_type="x", payload={})
    assert verify_chain(db)["checked"] == 1


def test_rejects_timezone_naive_timestamp():
    db = connect(":memory:")
    with pytest.raises(ValueError, match="timezone"):
        append_event(db, event_id="e", actor="a", event_type="x", payload={},
                     occurred_at="2026-11-30T08:00:00")


def test_update_and_delete_are_blocked():
    db = connect(":memory:")
    append_event(db, event_id="e", actor="a", event_type="x", payload={})
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE iip_event_journal SET actor='tampered' WHERE event_id='e'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("DELETE FROM iip_event_journal WHERE event_id='e'")
    assert verify_chain(db)["valid"] is True


def test_payload_must_be_json_serializable_and_finite():
    db = connect(":memory:")
    with pytest.raises(ValueError):
        append_event(db, event_id="e", actor="a", event_type="x", payload={"bad": float("nan")})
