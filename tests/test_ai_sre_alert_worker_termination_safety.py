"""Safety contract for termination during a leased investigation."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.alert_worker import DurableAlertWorker
from services.ai_sre_agent.alert_worker_shutdown import (
    WorkerTerminationRequested,
)


def make_claim():
    return {
        "fingerprint": "termination-test",
        "started_at": "2026-11-09T00:00:00+00:00",
        "lease_token": "termination-lease",
        "incident": {
            "incident_id": "termination-incident",
        },
    }


def test_termination_does_not_complete_or_fail_claim():
    inbox = Mock()
    inbox.claim_next.return_value = make_claim()

    handler = Mock(
        side_effect=WorkerTerminationRequested("Worker termination requested.")
    )

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=handler,
    )

    with pytest.raises(WorkerTerminationRequested):
        worker.run_once()

    handler.assert_called_once()

    inbox.complete.assert_not_called()
    inbox.fail_claim.assert_not_called()


def test_successful_processing_still_completes_claim():
    inbox = Mock()
    inbox.claim_next.return_value = make_claim()
    inbox.complete.return_value = True

    handler = Mock()

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=handler,
    )

    assert worker.run_once() is True

    handler.assert_called_once()
    inbox.complete.assert_called_once()
    inbox.fail_claim.assert_not_called()


def test_regular_investigation_failure_remains_terminal():
    inbox = Mock()
    inbox.claim_next.return_value = make_claim()
    inbox.fail_claim.return_value = True

    handler = Mock(side_effect=RuntimeError("Investigation failed."))

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=handler,
    )

    with pytest.raises(
        RuntimeError,
        match="Investigation failed",
    ):
        worker.run_once()

    inbox.fail_claim.assert_called_once_with(
        fingerprint="termination-test",
        started_at="2026-11-09T00:00:00+00:00",
        lease_token="termination-lease",
        retryable=False,
    )

    inbox.complete.assert_not_called()
