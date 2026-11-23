"""Concurrent multi-inbox claim and persistence safety tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.models import AlertStatus, Incident


def make_incident(index: int) -> Incident:
    return Incident(
        fingerprint=f"multi-worker-{index}",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        instance=f"test-instance-{index}",
        summary=f"Concurrent claim test {index}",
        started_at=datetime(
            2026,
            11,
            10,
            tzinfo=timezone.utc,
        ),
        resolved_at=None,
    )


def test_four_workers_claim_four_distinct_incidents(tmp_path):
    path = tmp_path / "multi-worker.sqlite3"

    inboxes = [SQLiteAlertInbox(path) for _ in range(4)]

    incidents = tuple(make_incident(index) for index in range(4))

    assert inboxes[0].enqueue(incidents) == 4

    barrier = Barrier(4)

    def claim_one(inbox):
        barrier.wait(timeout=10)

        return inbox.claim_next(
            lease_seconds=300.0,
        )

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(claim_one, inbox) for inbox in inboxes]

        claims = [future.result(timeout=20) for future in futures]

    assert all(claim is not None for claim in claims)

    fingerprints = [claim["fingerprint"] for claim in claims]

    assert len(fingerprints) == 4
    assert len(set(fingerprints)) == 4

    assert set(fingerprints) == {incident.fingerprint for incident in incidents}

    lease_tokens = [claim["lease_token"] for claim in claims]

    assert len(set(lease_tokens)) == 4

    # Complete every claimed incident using its lease token.
    for inbox, claim in zip(inboxes, claims, strict=True):
        assert inbox.complete(
            fingerprint=claim["fingerprint"],
            started_at=claim["started_at"],
            lease_token=claim["lease_token"],
        )

    # Completed incidents must remain unavailable
    # after opening a new inbox instance.
    reopened = SQLiteAlertInbox(path)

    assert reopened.claim_next() is None


def test_four_workers_contend_for_one_incident(tmp_path):
    path = tmp_path / "single-claim.sqlite3"

    inboxes = [SQLiteAlertInbox(path) for _ in range(4)]

    incident = make_incident(100)

    assert inboxes[0].enqueue((incident,)) == 1

    barrier = Barrier(4)

    def claim_one(inbox):
        barrier.wait(timeout=10)

        return inbox.claim_next(
            lease_seconds=300.0,
        )

    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(claim_one, inbox) for inbox in inboxes]

        claims = [future.result(timeout=20) for future in futures]

    successful = [
        (inbox, claim)
        for inbox, claim in zip(inboxes, claims, strict=True)
        if claim is not None
    ]

    # Only one worker may acquire the incident.
    assert len(successful) == 1

    winning_inbox, claim = successful[0]

    assert claim["fingerprint"] == incident.fingerprint

    assert winning_inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )

    reopened = SQLiteAlertInbox(path)

    assert reopened.claim_next() is None
