"""Persistent acknowledgement contract for investigation failures."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.alert_investigation import GuardedIncidentHandler
from services.ai_sre_agent.alert_worker import DurableAlertWorker
from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.models import AlertStatus, Incident


def make_incident() -> Incident:
    return Incident(
        fingerprint="deadline-persistence-test",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        instance="isolated-test",
        summary="Deadline acknowledgement regression",
        started_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
        resolved_at=None,
    )


@pytest.mark.parametrize(
    "failure",
    [
        InvestigationDeadlineExceeded("Deadline exceeded"),
        InvestigationCancelled("Investigation cancelled"),
        RuntimeError("Investigation failed"),
    ],
)
def test_investigation_failure_is_terminal_and_durable(
    tmp_path, failure
):
    path = tmp_path / "alert-inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)

    assert inbox.enqueue((make_incident(),)) == 1

    service = Mock()
    service.investigate.side_effect = failure

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=GuardedIncidentHandler(
            service=service,
            deadline_seconds=180.0,
        ),
        lease_seconds=300.0,
    )

    with pytest.raises(type(failure)):
        worker.run_once()

    service.investigate.assert_called_once()

    with sqlite3.connect(path) as db:
        row = db.execute(
            "SELECT state, attempts FROM alert_delivery"
        ).fetchone()

    assert row == ("failed", 1)

    reopened = SQLiteAlertInbox(path)
    assert reopened.claim_next() is None
