"""Tests for the single-claim durable alert worker."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.alert_worker import DurableAlertWorker


def make_claim():
    return {
        "fingerprint": "worker-test",
        "started_at": "2026-11-09T00:00:00+00:00",
        "lease_token": "test-lease-token",
        "incident": {"incident_id": "test-incident"},
    }


def test_empty_inbox_does_not_investigate():
    inbox = Mock()
    inbox.claim_next.return_value = None
    handler = Mock()

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=handler,
    )

    assert worker.run_once() is False
    handler.assert_not_called()
    inbox.complete.assert_not_called()
    inbox.fail_claim.assert_not_called()


def test_successful_investigation_completes_claim():
    inbox = Mock()
    inbox.claim_next.return_value = make_claim()
    inbox.complete.return_value = True
    handler = Mock()

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=handler,
    )

    assert worker.run_once() is True

    handler.assert_called_once_with({"incident_id": "test-incident"})
    inbox.complete.assert_called_once_with(
        fingerprint="worker-test",
        started_at="2026-11-09T00:00:00+00:00",
        lease_token="test-lease-token",
    )
    inbox.fail_claim.assert_not_called()


def test_handler_failure_is_acknowledged():
    inbox = Mock()
    inbox.claim_next.return_value = make_claim()
    inbox.fail_claim.return_value = True

    handler = Mock(side_effect=ValueError("Investigation failed."))

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=handler,
    )

    with pytest.raises(ValueError, match="Investigation failed"):
        worker.run_once()

    inbox.fail_claim.assert_called_once_with(
        fingerprint="worker-test",
        started_at="2026-11-09T00:00:00+00:00",
        lease_token="test-lease-token",
        retryable=False,
    )
    inbox.complete.assert_not_called()


def test_rejected_completion_fails_closed():
    inbox = Mock()
    inbox.claim_next.return_value = make_claim()
    inbox.complete.return_value = False

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=Mock(),
    )

    with pytest.raises(
        RuntimeError,
        match="completion acknowledgement rejected",
    ):
        worker.run_once()


def test_rejected_failure_acknowledgement_fails_closed():
    inbox = Mock()
    inbox.claim_next.return_value = make_claim()
    inbox.fail_claim.return_value = False

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=Mock(side_effect=ValueError("failure")),
    )

    with pytest.raises(
        RuntimeError,
        match="failure acknowledgement rejected",
    ):
        worker.run_once()


@pytest.mark.parametrize(
    "lease_seconds",
    [0, -1, 3601],
)
def test_invalid_lease_rejected(lease_seconds):
    with pytest.raises(ValueError):
        DurableAlertWorker(
            inbox=Mock(),
            handler=Mock(),
            lease_seconds=lease_seconds,
        )
