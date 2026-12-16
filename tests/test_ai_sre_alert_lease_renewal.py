"""Deterministic tests for fenced durable lease renewal."""

from datetime import datetime, timezone
from unittest.mock import patch

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.models import AlertStatus, Incident

CLOCK = "services.ai_sre_agent.alert_inbox.time.time"
T0 = 1_800_000_000.0


def make_inbox(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "lease-test.sqlite3")

    incident = Incident(
        fingerprint="renewal-test",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        started_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
    )

    assert inbox.enqueue((incident,)) == 1
    return inbox


def renew(inbox, claim, seconds=30):
    return inbox.renew_lease(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
        lease_seconds=seconds,
    )


def complete(inbox, claim):
    return inbox.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )


def test_renewal_extends_valid_lease(tmp_path):
    inbox = make_inbox(tmp_path)

    with patch(CLOCK, return_value=T0):
        claim = inbox.claim_next(lease_seconds=10)

    with patch(CLOCK, return_value=T0 + 3):
        assert renew(inbox, claim) is True

    # Completion succeeds beyond the original 10-second lease.
    with patch(CLOCK, return_value=T0 + 12):
        assert complete(inbox, claim) is True


def test_expired_claim_cannot_be_renewed(tmp_path):
    inbox = make_inbox(tmp_path)

    with patch(CLOCK, return_value=T0):
        claim = inbox.claim_next(lease_seconds=10)

    with patch(CLOCK, return_value=T0 + 11):
        assert renew(inbox, claim) is False
        assert complete(inbox, claim) is False


def test_wrong_token_cannot_renew(tmp_path):
    inbox = make_inbox(tmp_path)

    with patch(CLOCK, return_value=T0):
        claim = inbox.claim_next(lease_seconds=10)

    claim["lease_token"] = "invalid-token"

    with patch(CLOCK, return_value=T0 + 1):
        assert renew(inbox, claim) is False


def test_old_owner_cannot_renew_reclaimed_incident(tmp_path):
    inbox = make_inbox(tmp_path)

    with patch(CLOCK, return_value=T0):
        old = inbox.claim_next(lease_seconds=10)

    with patch(CLOCK, return_value=T0 + 11):
        assert inbox.recover_expired() == (1, 0)
        new = inbox.claim_next(lease_seconds=20)

    assert new is not None
    assert new["lease_token"] != old["lease_token"]

    with patch(CLOCK, return_value=T0 + 12):
        assert renew(inbox, old) is False
        assert renew(inbox, new) is True


@pytest.mark.parametrize(
    "duration",
    [0, -1, 3601, True, None, "30", float("nan"), float("inf")],
)
def test_invalid_renewal_duration_rejected(tmp_path, duration):
    inbox = make_inbox(tmp_path)

    with pytest.raises(ValueError, match="lease duration"):
        inbox.renew_lease(
            fingerprint="renewal-test",
            started_at="2026-11-09T00:00:00+00:00",
            lease_token="valid-token",
            lease_seconds=duration,
        )


def test_renewal_never_claims_pending_work(tmp_path):
    inbox = make_inbox(tmp_path)

    assert (
        inbox.renew_lease(
            fingerprint="renewal-test",
            started_at="2026-11-09T00:00:00+00:00",
            lease_token="nonexistent-token",
        )
        is False
    )

    assert inbox.pending_count() == 1
