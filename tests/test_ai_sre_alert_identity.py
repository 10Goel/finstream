"""Permanent alert identity and duplicate-safety tests."""

import sqlite3

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_inbox import incident


def identities(path):
    with sqlite3.connect(path) as connection:
        return connection.execute("""
            SELECT fingerprint, started_at
            FROM alert_identity
            ORDER BY fingerprint, started_at
        """).fetchall()


def test_identity_is_persisted(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)

    assert inbox.enqueue((incident("first"),)) == 1
    assert len(identities(path)) == 1

    restarted = SQLiteAlertInbox(path)

    assert restarted.enqueue((incident("first"),)) == 0
    assert len(identities(path)) == 1


def test_completed_identity_is_preserved(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)

    inbox.enqueue((incident("first"),))

    claim = inbox.claim_next()
    assert claim is not None

    assert inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )

    assert inbox.active_count() == 0
    assert len(identities(path)) == 1

    assert inbox.enqueue((incident("first"),)) == 0


def test_rejected_batch_does_not_write_identity(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path, max_pending=1)

    import pytest

    from services.ai_sre_agent.alert_inbox import (
        AlertInboxFullError,
    )

    with pytest.raises(AlertInboxFullError):
        inbox.enqueue((
            incident("first"),
            incident("second"),
        ))

    assert identities(path) == []
    assert inbox.active_count() == 0
