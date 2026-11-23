"""Transactional lease recovery and retry-limit tests."""

import sqlite3

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_inbox import incident


def expire_claim(path):
    """Simulate lease expiration without sleeping."""
    with sqlite3.connect(path) as db:
        db.execute("""
            UPDATE alert_delivery
            SET lease_until = 0
            WHERE state = 'processing'
        """)


def delivery_state(path):
    with sqlite3.connect(path) as db:
        return db.execute("""
            SELECT state, attempts
            FROM alert_delivery
        """).fetchone()


def test_expired_lease_returns_to_pending(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    inbox.enqueue((incident(),))

    first = inbox.claim_next()
    assert first is not None

    expire_claim(path)

    assert inbox.recover_expired() == (1, 0)
    assert delivery_state(path) == ("pending", 1)

    second = inbox.claim_next()
    assert second is not None

    assert second["lease_token"] != first["lease_token"]
    assert delivery_state(path) == ("processing", 2)

    assert not inbox.complete(
        fingerprint=first["fingerprint"],
        started_at=first["started_at"],
        lease_token=first["lease_token"],
    )

    assert inbox.complete(
        fingerprint=second["fingerprint"],
        started_at=second["started_at"],
        lease_token=second["lease_token"],
    )


def test_exhausted_attempts_become_failed(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    inbox.enqueue((incident(),))

    for attempt in range(1, 4):
        claim = inbox.claim_next()
        assert claim is not None

        expire_claim(path)

        if attempt < 3:
            assert inbox.recover_expired() == (1, 0)
        else:
            assert inbox.recover_expired() == (0, 1)

    assert delivery_state(path) == ("failed", 3)
    assert inbox.claim_next() is None

    assert not inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )


def test_recovery_is_idempotent(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    inbox.enqueue((incident(),))

    assert inbox.claim_next() is not None
    expire_claim(path)

    assert inbox.recover_expired() == (1, 0)
    assert inbox.recover_expired() == (0, 0)
    assert delivery_state(path) == ("pending", 1)


def test_active_lease_is_not_recovered(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    inbox.enqueue((incident(),))

    claim = inbox.claim_next(lease_seconds=300)
    assert claim is not None

    assert inbox.recover_expired() == (0, 0)
    assert delivery_state(path) == ("processing", 1)

    assert inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )

    assert inbox.recover_expired() == (0, 0)
    assert delivery_state(path) == ("completed", 1)
