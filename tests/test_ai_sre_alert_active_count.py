"""Tests for active-alert accounting."""

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_inbox import incident


def test_active_count_tracks_pending_and_processing(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "inbox.sqlite3")

    assert inbox.active_count() == 0

    inbox.enqueue((
        incident("first"),
        incident("second"),
    ))

    assert inbox.active_count() == 2

    claim = inbox.claim_next()
    assert claim is not None

    assert inbox.active_count() == 2

    assert inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )

    assert inbox.active_count() == 1

    # Original incident history is still retained.
    assert inbox.pending_count() == 2


def test_failed_delivery_releases_active_capacity(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "inbox.sqlite3")

    inbox.enqueue((incident("first"),))

    claim = inbox.claim_next()
    assert claim is not None

    assert inbox.fail_claim(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
        retryable=False,
    )

    assert inbox.active_count() == 0
    assert inbox.delivery_state_counts()["failed"] == 1

    # Failure does not remove historical identity.
    assert inbox.pending_count() == 1

    # Duplicate must not be admitted again.
    assert inbox.enqueue((incident("first"),)) == 0
