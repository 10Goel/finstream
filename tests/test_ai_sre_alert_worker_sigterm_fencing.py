"""Deterministic SIGTERM and durable-lease safety tests."""

from __future__ import annotations

import signal
from unittest.mock import Mock, patch

import pytest

from services.ai_sre_agent.alert_worker import DurableAlertWorker
from services.ai_sre_agent.alert_worker_shutdown import (
    WorkerTerminationRequested,
    sigterm_shutdown_scope,
)


def make_claim():
    return {
        "fingerprint": "sigterm-fencing-test",
        "started_at": "2026-11-09T00:00:00+00:00",
        "lease_token": "sigterm-fencing-token",
        "incident": {"incident_id": "test-incident"},
    }


def test_sigterm_handler_restored_after_termination():
    previous_handler = Mock()
    installed = []

    def fake_signal(signum, handler):
        assert signum == signal.SIGTERM
        installed.append(handler)
        return previous_handler

    with (
        patch(
            "services.ai_sre_agent.alert_worker_shutdown.signal.signal",
            side_effect=fake_signal,
        ),
        pytest.raises(WorkerTerminationRequested),
        sigterm_shutdown_scope(),
    ):
        assert len(installed) == 1
        installed[0](signal.SIGTERM, None)

    assert len(installed) == 2
    assert installed[1] is previous_handler


def test_sigterm_preserves_active_worker_claim():
    inbox = Mock()
    inbox.claim_next.return_value = make_claim()

    previous_handler = Mock()
    installed = []

    def fake_signal(signum, handler):
        assert signum == signal.SIGTERM
        installed.append(handler)
        return previous_handler

    def interrupted_investigation(document):
        assert document["incident_id"] == "test-incident"
        installed[0](signal.SIGTERM, None)

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=interrupted_investigation,
    )

    with (
        patch(
            "services.ai_sre_agent.alert_worker_shutdown.signal.signal",
            side_effect=fake_signal,
        ),
        pytest.raises(WorkerTerminationRequested),
        sigterm_shutdown_scope(),
    ):
        worker.run_once()

    inbox.claim_next.assert_called_once()
    inbox.complete.assert_not_called()
    inbox.fail_claim.assert_not_called()

    assert len(installed) == 2
    assert installed[1] is previous_handler
