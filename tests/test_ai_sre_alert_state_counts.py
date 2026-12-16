"""Read-only alert delivery state accounting."""

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_inbox import incident


def make_inbox(tmp_path):
    return SQLiteAlertInbox(tmp_path / "inbox.sqlite3")


def test_empty_inbox_reports_zero_counts(tmp_path):
    inbox = make_inbox(tmp_path)

    assert inbox.delivery_state_counts() == {
        "pending": 0,
        "processing": 0,
        "completed": 0,
        "failed": 0,
    }


def test_claim_and_completion_update_counts(tmp_path):
    inbox = make_inbox(tmp_path)
    inbox.enqueue((incident("first"),))

    assert inbox.delivery_state_counts()["pending"] == 1

    claim = inbox.claim_next()
    assert claim is not None

    assert inbox.delivery_state_counts()["processing"] == 1

    assert inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )

    counts = inbox.delivery_state_counts()

    assert counts["completed"] == 1
    assert counts["pending"] == 0
    assert counts["processing"] == 0


def test_failure_updates_state_counts(tmp_path):
    inbox = make_inbox(tmp_path)
    inbox.enqueue((incident("first"),))

    claim = inbox.claim_next()
    assert claim is not None

    assert inbox.fail_claim(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
        retryable=False,
    )

    counts = inbox.delivery_state_counts()

    assert counts["failed"] == 1
    assert counts["processing"] == 0
    assert sum(counts.values()) == 1
