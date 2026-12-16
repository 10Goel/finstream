"""Cross-instance SQLite claim safety for the durable alert worker."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.models import AlertStatus, Incident


def make_incident() -> Incident:
    return Incident(
        fingerprint="shared-sqlite-test",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        instance="test-instance",
        summary="Concurrent claim safety test",
        started_at=datetime(2026, 11, 10, tzinfo=timezone.utc),
        resolved_at=None,
    )


def test_two_inboxes_cannot_claim_same_alert(tmp_path):
    path = tmp_path / "shared-inbox.sqlite3"

    first_inbox = SQLiteAlertInbox(path)
    second_inbox = SQLiteAlertInbox(path)

    incident = make_incident()

    assert first_inbox.enqueue((incident,)) == 1

    barrier = Barrier(2)

    def claim(inbox):
        barrier.wait(timeout=5)
        return inbox.claim_next(lease_seconds=300.0)

    with ThreadPoolExecutor(max_workers=2) as executor:
        first_future = executor.submit(claim, first_inbox)
        second_future = executor.submit(claim, second_inbox)

        first_claim = first_future.result(timeout=10)
        second_claim = second_future.result(timeout=10)

    claims = [item for item in (first_claim, second_claim) if item is not None]

    assert len(claims) == 1

    claim_document = claims[0]

    assert claim_document["fingerprint"] == incident.fingerprint

    assert first_inbox.complete(
        fingerprint=claim_document["fingerprint"],
        started_at=claim_document["started_at"],
        lease_token=claim_document["lease_token"],
    )

    reopened = SQLiteAlertInbox(path)

    assert reopened.claim_next() is None
