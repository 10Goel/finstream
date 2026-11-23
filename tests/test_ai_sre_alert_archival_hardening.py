"""Additional safety tests for terminal alert archival."""

import sqlite3
from datetime import datetime, timezone

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_inbox import incident

CUTOFF = datetime(2025, 1, 1, tzinfo=timezone.utc)


def test_processing_lease_is_never_archived(tmp_path):
    path = tmp_path / "processing.sqlite3"
    inbox = SQLiteAlertInbox(path)

    assert inbox.enqueue((incident("processing"),)) == 1

    claim = inbox.claim_next()
    assert claim is not None

    # Simulate an old processing timestamp.
    with sqlite3.connect(path) as db:
        db.execute("""
            UPDATE alert_delivery
            SET updated_at = '2020-01-01 00:00:00'
            WHERE fingerprint = ?
              AND started_at = ?
        """, (
            claim["fingerprint"],
            claim["started_at"],
        ))

    assert inbox.archive_terminal(before=CUTOFF) == 0
    assert inbox.active_count() == 1

    with sqlite3.connect(path) as db:
        state = db.execute("""
            SELECT state FROM alert_delivery
            WHERE fingerprint = ?
              AND started_at = ?
        """, (
            claim["fingerprint"],
            claim["started_at"],
        )).fetchone()

        assert state == ("processing",)

        archived = db.execute(
            "SELECT COUNT(*) FROM alert_archive"
        ).fetchone()[0]

        assert archived == 0


def test_archived_identity_survives_restart(tmp_path):
    path = tmp_path / "archived.sqlite3"

    inbox = SQLiteAlertInbox(path)

    assert inbox.enqueue((incident("archived"),)) == 1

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
        """, (
            claim["fingerprint"],
            claim["started_at"],
        ))

    assert inbox.archive_terminal(before=CUTOFF) == 1

    # Reopen the same database to simulate restart.
    restarted = SQLiteAlertInbox(path)

    assert restarted.enqueue((incident("archived"),)) == 0
    assert restarted.archive_terminal(before=CUTOFF) == 0

    with sqlite3.connect(path) as db:
        identity_count = db.execute(
            "SELECT COUNT(*) FROM alert_identity"
        ).fetchone()[0]

        archive = db.execute("""
            SELECT incident_json, delivery_state
            FROM alert_archive
        """).fetchone()

        assert identity_count == 1
        assert archive is not None
        assert archive[1] == "completed"
        assert "archived" in archive[0]

        assert db.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0] == "ok"
