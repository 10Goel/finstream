"""Transactional terminal-alert archival regression tests."""

import sqlite3
from datetime import datetime, timezone

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_inbox import incident

CUTOFF = datetime(2025, 1, 1, tzinfo=timezone.utc)


def count(db, table):
    return db.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]


def make_completed(inbox, path, name):
    assert inbox.enqueue((incident(name),)) == 1

    claim = inbox.claim_next()
    assert claim is not None

    assert inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )

    with sqlite3.connect(path) as db:
        db.execute("""
            UPDATE alert_delivery
            SET updated_at = '2020-01-01 00:00:00'
            WHERE fingerprint = ?
              AND started_at = ?
        """, (claim["fingerprint"], claim["started_at"]))


def test_archive_preserves_identity_and_payload(tmp_path):
    path = tmp_path / "alerts.sqlite3"
    inbox = SQLiteAlertInbox(path)

    make_completed(inbox, path, "first")

    assert inbox.archive_terminal(before=CUTOFF) == 1

    with sqlite3.connect(path) as db:
        assert count(db, "alert_archive") == 1
        assert count(db, "alert_identity") == 1
        assert count(db, "alert_inbox") == 0
        assert count(db, "alert_delivery") == 0

        state, document = db.execute("""
            SELECT delivery_state, incident_json
            FROM alert_archive
        """).fetchone()

        assert state == "completed"
        assert "first" in document

    restarted = SQLiteAlertInbox(path)

    assert restarted.enqueue((incident("first"),)) == 0
    assert restarted.archive_terminal(before=CUTOFF) == 0


def test_active_alert_is_not_archived(tmp_path):
    path = tmp_path / "alerts.sqlite3"
    inbox = SQLiteAlertInbox(path)

    assert inbox.enqueue((incident("active"),)) == 1

    with sqlite3.connect(path) as db:
        db.execute("""
            UPDATE alert_delivery
            SET updated_at = '2020-01-01 00:00:00'
        """)

    assert inbox.archive_terminal(before=CUTOFF) == 0
    assert inbox.active_count() == 1

    with sqlite3.connect(path) as db:
        assert count(db, "alert_archive") == 0
        assert count(db, "alert_inbox") == 1


def test_archive_is_bounded(tmp_path):
    path = tmp_path / "alerts.sqlite3"
    inbox = SQLiteAlertInbox(path)

    make_completed(inbox, path, "first")
    make_completed(inbox, path, "second")

    assert inbox.archive_terminal(before=CUTOFF, limit=1) == 1
    assert inbox.archive_terminal(before=CUTOFF, limit=1) == 1
    assert inbox.archive_terminal(before=CUTOFF, limit=1) == 0

    with sqlite3.connect(path) as db:
        assert count(db, "alert_archive") == 2
        assert count(db, "alert_identity") == 2


def test_archive_rolls_back_on_delete_failure(tmp_path):
    path = tmp_path / "alerts.sqlite3"
    inbox = SQLiteAlertInbox(path)

    make_completed(inbox, path, "first")

    with sqlite3.connect(path) as db:
        db.execute("""
            CREATE TRIGGER block_archive_delete
            BEFORE DELETE ON alert_inbox
            BEGIN
                SELECT RAISE(ABORT, 'simulated failure');
            END
        """)

    with pytest.raises(sqlite3.IntegrityError):
        inbox.archive_terminal(before=CUTOFF)

    with sqlite3.connect(path) as db:
        assert count(db, "alert_archive") == 0
        assert count(db, "alert_inbox") == 1
        assert count(db, "alert_delivery") == 1
        assert count(db, "alert_identity") == 1


def test_invalid_archive_arguments(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "alerts.sqlite3")

    with pytest.raises(ValueError):
        inbox.archive_terminal(
            before=datetime(2025, 1, 1)  # noqa: DTZ001
        )

    with pytest.raises(ValueError):
        inbox.archive_terminal(before=CUTOFF, limit=0)

    with pytest.raises(ValueError):
        inbox.archive_terminal(before=CUTOFF, limit=True)
