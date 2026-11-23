"""Capacity accounting without deleting durable alert history."""

import pytest

from services.ai_sre_agent.alert_inbox import (
    AlertInboxFullError,
    SQLiteAlertInbox,
)
from tests.test_ai_sre_alert_inbox import incident


def make_inbox(tmp_path):
    return SQLiteAlertInbox(
        tmp_path / "inbox.sqlite3",
        max_pending=1,
    )


def complete(inbox, claim):
    return inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )


def test_completed_alert_releases_capacity(tmp_path):
    inbox = make_inbox(tmp_path)

    assert inbox.enqueue((incident("first"),)) == 1

    claim = inbox.claim_next()
    assert claim is not None
    assert complete(inbox, claim)

    assert inbox.enqueue((incident("second"),)) == 1
    assert inbox.pending_count() == 2


def test_failed_alert_releases_capacity(tmp_path):
    inbox = make_inbox(tmp_path)

    assert inbox.enqueue((incident("first"),)) == 1

    claim = inbox.claim_next()
    assert claim is not None

    assert inbox.fail_claim(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
        retryable=False,
    )

    assert inbox.enqueue((incident("second"),)) == 1


def test_processing_alert_still_consumes_capacity(tmp_path):
    inbox = make_inbox(tmp_path)

    assert inbox.enqueue((incident("first"),)) == 1
    claim = inbox.claim_next()
    assert claim is not None

    with pytest.raises(AlertInboxFullError):
        inbox.enqueue((incident("second"),))

    assert inbox.pending_count() == 1


def test_completed_duplicate_remains_idempotent(tmp_path):
    inbox = make_inbox(tmp_path)

    first = incident("first")

    assert inbox.enqueue((first,)) == 1

    claim = inbox.claim_next()
    assert claim is not None
    assert complete(inbox, claim)

    assert inbox.enqueue((first,)) == 0
    assert inbox.claim_next() is None
    assert inbox.pending_count() == 1


def test_full_batch_rolls_back_atomically(tmp_path):
    inbox = make_inbox(tmp_path)

    first = incident("first")
    second = incident("second")

    with pytest.raises(AlertInboxFullError):
        inbox.enqueue((first, second))

    assert inbox.pending_count() == 0

    assert inbox.enqueue((first,)) == 1
