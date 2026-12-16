"""Boundary and consistency tests for AI-SRE archival."""

import sqlite3
from datetime import datetime, timezone

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_archival import make_completed
from tests.test_ai_sre_alert_inbox import incident

CUTOFF = datetime(2025, 1, 1, tzinfo=timezone.utc)


def table_count(db, table):
    allowed = {
        "alert_inbox",
        "alert_delivery",
        "alert_identity",
        "alert_archive",
    }
    assert table in allowed

    return db.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]


def test_exact_cutoff_is_not_archived(tmp_path):
    path = tmp_path / "boundary.sqlite3"
    inbox = SQLiteAlertInbox(path)

    make_completed(inbox, path, "boundary")

    with sqlite3.connect(path) as db:
        db.execute("""
            UPDATE alert_delivery
            SET updated_at = '2025-01-01 00:00:00'
        """)

    assert inbox.archive_terminal(before=CUTOFF) == 0

    with sqlite3.connect(path) as db:
        assert table_count(db, "alert_archive") == 0
        assert table_count(db, "alert_delivery") == 1
        assert table_count(db, "alert_identity") == 1


def test_archive_collision_rolls_back(tmp_path):
    path = tmp_path / "collision.sqlite3"
    inbox = SQLiteAlertInbox(path)

    make_completed(inbox, path, "collision")

    with sqlite3.connect(path) as db:
        row = db.execute("""
            SELECT
                i.fingerprint,
                i.started_at,
                i.incident_json,
                d.state,
                d.updated_at
            FROM alert_inbox AS i
            JOIN alert_delivery AS d
              ON i.fingerprint = d.fingerprint
             AND i.started_at = d.started_at
        """).fetchone()

        assert row is not None

        db.execute("""
            INSERT INTO alert_archive (
                fingerprint,
                started_at,
                incident_json,
                delivery_state,
                delivery_updated_at
            )
            VALUES (?, ?, ?, ?, ?)
        """, row)

    with pytest.raises(sqlite3.IntegrityError):
        inbox.archive_terminal(before=CUTOFF)

    with sqlite3.connect(path) as db:
        assert table_count(db, "alert_inbox") == 1
        assert table_count(db, "alert_delivery") == 1
        assert table_count(db, "alert_identity") == 1
        assert table_count(db, "alert_archive") == 1

        assert db.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"


def test_archived_records_do_not_consume_capacity(tmp_path):
    path = tmp_path / "capacity.sqlite3"

    inbox = SQLiteAlertInbox(path, max_pending=1)

    make_completed(inbox, path, "first")

    assert inbox.archive_terminal(before=CUTOFF) == 1
    assert inbox.active_count() == 0

    # The archived identity remains permanently reserved.
    assert inbox.enqueue((incident("first"),)) == 0

    # A new and distinct incident can use the freed slot.
    assert inbox.enqueue((incident("second"),)) == 1
    assert inbox.active_count() == 1

    with sqlite3.connect(path) as db:
        assert table_count(db, "alert_archive") == 1
        assert table_count(db, "alert_identity") == 2
        assert table_count(db, "alert_inbox") == 1
