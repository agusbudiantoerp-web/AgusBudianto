"""Append-only local event journal for IIP previews.

This SQLite backend is suitable for a single-host/local deployment only.
Streamlit Cloud's local filesystem is ephemeral; configure managed PostgreSQL
before treating events as durable production records.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

GENESIS_HASH = "0" * 64


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def connect(database: str | Path) -> sqlite3.Connection:
    """Open and initialize the journal at an explicit operator-selected path."""
    path = str(database)
    if path != ":memory:":
        Path(path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 15000")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS iip_event_journal (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL UNIQUE,
            occurred_at TEXT NOT NULL,
            actor TEXT NOT NULL,
            event_type TEXT NOT NULL,
            payload_json TEXT NOT NULL,
            previous_hash TEXT NOT NULL,
            event_hash TEXT NOT NULL UNIQUE
        );
        CREATE TRIGGER IF NOT EXISTS iip_event_no_update
        BEFORE UPDATE ON iip_event_journal
        BEGIN SELECT RAISE(ABORT, 'event journal is append-only'); END;
        CREATE TRIGGER IF NOT EXISTS iip_event_no_delete
        BEFORE DELETE ON iip_event_journal
        BEGIN SELECT RAISE(ABORT, 'event journal is append-only'); END;
        """
    )
    return conn


def append_event(
    conn: sqlite3.Connection,
    *,
    event_id: str,
    actor: str,
    event_type: str,
    payload: dict[str, Any],
    occurred_at: str | None = None,
) -> dict[str, Any]:
    """Atomically append an event with a SHA-256 link to the preceding event."""
    for name, value in (("event_id", event_id), ("actor", actor), ("event_type", event_type)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    payload_json = _canonical(payload)
    timestamp = occurred_at or datetime.now(timezone.utc).isoformat()
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("occurred_at must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError("occurred_at must include a timezone")
    conn.execute("BEGIN IMMEDIATE")
    try:
        previous = conn.execute(
            "SELECT event_hash FROM iip_event_journal ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
        previous_hash = previous["event_hash"] if previous else GENESIS_HASH
        body = {
            "event_id": event_id,
            "occurred_at": timestamp,
            "actor": actor,
            "event_type": event_type,
            "payload_json": payload_json,
            "previous_hash": previous_hash,
        }
        event_hash = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
        conn.execute(
            """INSERT INTO iip_event_journal
               (event_id, occurred_at, actor, event_type, payload_json, previous_hash, event_hash)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (event_id, timestamp, actor, event_type, payload_json, previous_hash, event_hash),
        )
        sequence = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
    return {**body, "sequence": sequence, "event_hash": event_hash, "payload": payload}


def verify_chain(conn: sqlite3.Connection) -> dict[str, Any]:
    """Verify ordering, payload canonicalization, links, and hashes."""
    rows = conn.execute("SELECT * FROM iip_event_journal ORDER BY sequence").fetchall()
    previous_hash = GENESIS_HASH
    for expected_sequence, row in enumerate(rows, start=1):
        if row["sequence"] != expected_sequence:
            return {"valid": False, "checked": expected_sequence - 1, "failed_sequence": row["sequence"]}
        if row["previous_hash"] != previous_hash:
            return {"valid": False, "checked": expected_sequence - 1, "failed_sequence": row["sequence"]}
        try:
            payload = json.loads(row["payload_json"])
            if _canonical(payload) != row["payload_json"]:
                raise ValueError("non-canonical payload")
            body = {
                "event_id": row["event_id"],
                "occurred_at": row["occurred_at"],
                "actor": row["actor"],
                "event_type": row["event_type"],
                "payload_json": row["payload_json"],
                "previous_hash": row["previous_hash"],
            }
            expected_hash = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
        except (ValueError, TypeError, json.JSONDecodeError):
            return {"valid": False, "checked": expected_sequence - 1, "failed_sequence": row["sequence"]}
        if row["event_hash"] != expected_hash:
            return {"valid": False, "checked": expected_sequence - 1, "failed_sequence": row["sequence"]}
        previous_hash = row["event_hash"]
    return {"valid": True, "checked": len(rows), "head_hash": previous_hash}
