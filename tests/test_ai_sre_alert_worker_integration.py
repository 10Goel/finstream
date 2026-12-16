"""Integration tests for durable guarded alert processing."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.alert_investigation import (
    GuardedIncidentHandler,
)
from services.ai_sre_agent.alert_worker import DurableAlertWorker
from services.ai_sre_agent.models import AlertStatus, Incident


def make_incident() -> Incident:
    return Incident(
        fingerprint="worker-integration-test",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        instance="integration-test",
        summary="Integration test alert",
        started_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
        resolved_at=None,
    )


def delivery_state(path) -> str:
    with sqlite3.connect(path) as connection:
        row = connection.execute("SELECT state FROM alert_delivery").fetchone()

    assert row is not None
    return row[0]


def test_real_inbox_completes_guarded_investigation(tmp_path):
    path = tmp_path / "worker.sqlite3"
    inbox = SQLiteAlertInbox(path)

    incident = make_incident()

    assert inbox.enqueue((incident,)) == 1
    assert inbox.enqueue((incident,)) == 0

    service = Mock()
    service.investigate.return_value = Mock()

    handler = GuardedIncidentHandler(service=service)

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=handler,
    )

    assert worker.run_once() is True

    service.investigate.assert_called_once()

    received = service.investigate.call_args.kwargs["incident"]

    assert received.incident_id == incident.incident_id
    assert received.fingerprint == incident.fingerprint
    assert received.alert_status is AlertStatus.FIRING

    assert delivery_state(path) == "completed"

    # Completed incidents must not be claimed again.
    assert worker.run_once() is False
    service.investigate.assert_called_once()


def test_real_inbox_persists_investigation_failure(tmp_path):
    path = tmp_path / "failed-worker.sqlite3"
    inbox = SQLiteAlertInbox(path)

    incident = make_incident()
    assert inbox.enqueue((incident,)) == 1

    service = Mock()
    service.investigate.side_effect = RuntimeError("Simulated investigation failure.")

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=GuardedIncidentHandler(service=service),
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated investigation failure",
    ):
        worker.run_once()

    assert delivery_state(path) == "failed"

    # A failed claim cannot be silently reprocessed.
    assert worker.run_once() is False
    service.investigate.assert_called_once()
