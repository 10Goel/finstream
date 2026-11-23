"""Durable recovery and stale-worker fencing tests."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.models import AlertStatus, Incident


def make_incident():
    return Incident(
        fingerprint="lease-fencing-test",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        instance="isolated-test",
        summary="Synthetic lease fencing test",
        started_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
        resolved_at=None,
    )


def test_unexpired_claim_is_not_recovered(tmp_path):
    path = tmp_path / "unexpired.sqlite3"
    inbox = SQLiteAlertInbox(path)

    incident = make_incident()

    with patch(
        "services.ai_sre_agent.alert_inbox.time.time",
        return_value=1000.0,
    ):
        assert inbox.enqueue((incident,)) == 1

        claim = inbox.claim_next(lease_seconds=300.0)

        assert claim is not None

    with patch(
        "services.ai_sre_agent.alert_inbox.time.time",
        return_value=1100.0,
    ):
        recovered = inbox.recover_expired()

        assert recovered == (0, 0)
        assert inbox.claim_next() is None


def test_expired_claim_recovery_fences_old_token(tmp_path):
    path = tmp_path / "expired.sqlite3"
    inbox = SQLiteAlertInbox(path)

    incident = make_incident()

    with patch(
        "services.ai_sre_agent.alert_inbox.time.time",
        return_value=1000.0,
    ):
        assert inbox.enqueue((incident,)) == 1

        old_claim = inbox.claim_next(lease_seconds=300.0)

        assert old_claim is not None

    fingerprint = old_claim["fingerprint"]
    started_at = old_claim["started_at"]
    old_token = old_claim["lease_token"]

    with patch(
        "services.ai_sre_agent.alert_inbox.time.time",
        return_value=1301.0,
    ):
        inbox.recover_expired()

        # The original lease must never regain authority.
        assert not inbox.complete(
            fingerprint=fingerprint,
            started_at=started_at,
            lease_token=old_token,
        )

        assert not inbox.fail_claim(
            fingerprint=fingerprint,
            started_at=started_at,
            lease_token=old_token,
            retryable=False,
        )

        new_claim = inbox.claim_next(lease_seconds=300.0)

        assert new_claim is not None

        assert new_claim["fingerprint"] == fingerprint
        assert new_claim["started_at"] == started_at
        assert new_claim["lease_token"] != old_token

        # The newly authorized worker can complete the claim.
        assert inbox.complete(
            fingerprint=fingerprint,
            started_at=started_at,
            lease_token=new_claim["lease_token"],
        )

        assert inbox.claim_next() is None
