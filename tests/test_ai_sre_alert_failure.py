"""Fenced failure acknowledgement regression tests."""

import sqlite3

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_inbox import incident


def state(path):
    with sqlite3.connect(path) as connection:
        return connection.execute("""
            SELECT state, attempts
            FROM alert_delivery
        """).fetchone()


def fail(inbox, claim, **kwargs):
    return inbox.fail_claim(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
        **kwargs,
    )


def test_retryable_failure_returns_pending(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    inbox.enqueue((incident(),))

    first = inbox.claim_next()
    assert first is not None

    assert fail(inbox, first, retryable=True)
    assert state(path) == ("pending", 1)

    second = inbox.claim_next()
    assert second is not None
    assert second["lease_token"] != first["lease_token"]
    assert state(path) == ("processing", 2)

    assert not fail(inbox, first, retryable=True)

    assert inbox.complete(
        fingerprint=second["fingerprint"],
        started_at=second["started_at"],
        lease_token=second["lease_token"],
    )


def test_nonretryable_failure_is_terminal(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    inbox.enqueue((incident(),))

    claim = inbox.claim_next()
    assert claim is not None

    assert fail(inbox, claim, retryable=False)
    assert state(path) == ("failed", 1)
    assert inbox.claim_next() is None
    assert not fail(inbox, claim)


def test_retry_limit_is_enforced(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    inbox.enqueue((incident(),))

    for attempt in range(1, 4):
        claim = inbox.claim_next()
        assert claim is not None

        assert fail(
            inbox,
            claim,
            retryable=True,
            max_attempts=3,
        )

        if attempt < 3:
            assert state(path) == ("pending", attempt)
        else:
            assert state(path) == ("failed", 3)

    assert inbox.claim_next() is None


def test_expired_lease_cannot_report_failure(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    inbox.enqueue((incident(),))

    claim = inbox.claim_next()
    assert claim is not None

    with sqlite3.connect(path) as connection:
        connection.execute("""
            UPDATE alert_delivery
            SET lease_until = 0
        """)

    assert not fail(inbox, claim, retryable=True)
    assert state(path) == ("processing", 1)

    assert inbox.recover_expired() == (1, 0)
    assert state(path) == ("pending", 1)
