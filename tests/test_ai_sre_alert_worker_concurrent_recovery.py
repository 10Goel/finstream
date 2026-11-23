"""Concurrent lease recovery and stale-token safety tests."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from unittest.mock import patch

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.models import AlertStatus, Incident

CLOCK = "services.ai_sre_agent.alert_inbox.time.time"


def make_incident() -> Incident:
    return Incident(
        fingerprint="concurrent-recovery-test",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        instance="recovery-test-instance",
        summary="Concurrent recovery safety",
        started_at=datetime(
            2026,
            11,
            10,
            tzinfo=timezone.utc,
        ),
        resolved_at=None,
    )


def test_concurrent_recovery_fences_expired_worker(tmp_path):
    path = tmp_path / "concurrent-recovery.sqlite3"

    first_inbox = SQLiteAlertInbox(path)
    recovery_a = SQLiteAlertInbox(path)
    recovery_b = SQLiteAlertInbox(path)

    incident = make_incident()

    with patch(CLOCK, return_value=1000.0):
        assert first_inbox.enqueue((incident,)) == 1

        old_claim = first_inbox.claim_next(
            lease_seconds=10.0,
        )

    assert old_claim is not None

    fingerprint = old_claim["fingerprint"]
    started_at = old_claim["started_at"]
    old_token = old_claim["lease_token"]

    barrier = Barrier(2)

    def recover(inbox):
        barrier.wait(timeout=10)

        return inbox.recover_expired(
            max_attempts=3,
        )

    # Both recovery instances act after the first lease
    # has expired. Their database transactions must serialize.
    with patch(CLOCK, return_value=2000.0):
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(recover, recovery_a),
                executor.submit(recover, recovery_b),
            ]

            results = [future.result(timeout=20) for future in futures]

        assert len(results) == 2

        # A fresh worker acquires the recovered incident.
        new_claim = recovery_a.claim_next(
            lease_seconds=300.0,
        )

        assert new_claim is not None
        assert new_claim["fingerprint"] == fingerprint

        new_token = new_claim["lease_token"]

        assert new_token != old_token

        # No second worker may claim the active incident.
        assert recovery_b.claim_next() is None

        # The expired worker has lost authority.
        assert not first_inbox.complete(
            fingerprint=fingerprint,
            started_at=started_at,
            lease_token=old_token,
        )

        assert not first_inbox.fail_claim(
            fingerprint=fingerprint,
            started_at=started_at,
            lease_token=old_token,
            retryable=False,
        )

        assert not first_inbox.renew_lease(
            fingerprint=fingerprint,
            started_at=started_at,
            lease_token=old_token,
            lease_seconds=300.0,
        )

        # Only the newly authorized worker may complete.
        assert recovery_a.complete(
            fingerprint=fingerprint,
            started_at=started_at,
            lease_token=new_token,
        )

    reopened = SQLiteAlertInbox(path)

    # Completion must persist across database connections.
    assert reopened.claim_next() is None
