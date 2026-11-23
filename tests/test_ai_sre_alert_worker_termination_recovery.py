"""End-to-end recovery of an interrupted durable alert worker."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import Mock, patch

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.alert_worker import DurableAlertWorker
from services.ai_sre_agent.alert_worker_shutdown import (
    WorkerTerminationRequested,
)
from services.ai_sre_agent.models import AlertStatus, Incident


def make_incident() -> Incident:
    return Incident(
        fingerprint="termination-recovery-test",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        instance="isolated-test",
        summary="Interrupted worker recovery test",
        started_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
        resolved_at=None,
    )


def test_terminated_worker_recovers_after_lease_expiry(tmp_path):
    path = tmp_path / "termination-recovery.sqlite3"
    inbox = SQLiteAlertInbox(path)

    incident = make_incident()

    interrupted_handler = Mock(
        side_effect=WorkerTerminationRequested("Worker termination requested.")
    )

    interrupted_worker = DurableAlertWorker(
        inbox=inbox,
        handler=interrupted_handler,
        lease_seconds=300.0,
    )

    # Phase 1: Persist and claim an alert.
    # Termination must not complete or fail its claim.
    with patch(
        "services.ai_sre_agent.alert_inbox.time.time",
        return_value=1000.0,
    ):
        assert inbox.enqueue((incident,)) == 1

        with pytest.raises(WorkerTerminationRequested):
            interrupted_worker.run_once()

    interrupted_handler.assert_called_once()

    # Phase 2: The claim remains unavailable
    # while its original lease is still valid.
    with patch(
        "services.ai_sre_agent.alert_inbox.time.time",
        return_value=1100.0,
    ):
        assert inbox.claim_next() is None
        assert inbox.recover_expired() == (0, 0)

    # Phase 3: A controlled recovery occurs
    # only after the original lease expires.
    recovered_handler = Mock()

    recovered_worker = DurableAlertWorker(
        inbox=inbox,
        handler=recovered_handler,
        lease_seconds=300.0,
    )

    with patch(
        "services.ai_sre_agent.alert_inbox.time.time",
        return_value=1301.0,
    ):
        retried, failed = inbox.recover_expired()

        assert retried == 1
        assert failed == 0

        assert recovered_worker.run_once() is True

        # Completed alerts must never be claimed twice.
        assert recovered_worker.run_once() is False

    recovered_handler.assert_called_once()

    recovered_document = recovered_handler.call_args.args[0]

    assert recovered_document["incident_id"] == (incident.incident_id)
    assert recovered_document["fingerprint"] == (incident.fingerprint)

    # Verify persistence across a new inbox instance.
    reopened = SQLiteAlertInbox(path)

    with patch(
        "services.ai_sre_agent.alert_inbox.time.time",
        return_value=1400.0,
    ):
        assert reopened.claim_next() is None
