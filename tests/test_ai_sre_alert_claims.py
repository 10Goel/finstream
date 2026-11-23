"""Atomic claiming and fenced-completion tests."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_inbox import incident


def test_empty_inbox_has_no_claim(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "inbox.sqlite3")

    assert inbox.claim_next() is None


def test_claim_and_complete(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    assert inbox.enqueue((incident(),)) == 1

    claim = inbox.claim_next()

    assert claim is not None
    assert claim["incident"]["fingerprint"] == "first-alert"

    assert inbox.claim_next() is None

    assert inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )

    assert inbox.claim_next() is None

    assert not inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )


def test_wrong_lease_cannot_complete(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "inbox.sqlite3")
    inbox.enqueue((incident(),))

    claim = inbox.claim_next()
    assert claim is not None

    assert not inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token="incorrect-token",
    )

    assert inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )


def test_concurrent_workers_claim_only_once(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    inbox.enqueue((incident(),))

    barrier = Barrier(8)

    def worker(_):
        local = SQLiteAlertInbox(path)
        barrier.wait(timeout=10)
        return local.claim_next()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(worker, range(8)))

    claims = [item for item in results if item is not None]

    assert len(claims) == 1
