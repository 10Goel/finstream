"""Deadline propagation through internal AI-SRE execution."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import Mock

import pytest
from fastapi import FastAPI

from services.ai_sre_agent.execution import (
    run_internal_investigation,
)
from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.models import (
    AlertStatus,
    Incident,
)


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_runtime():
    app = FastAPI()
    orchestrator = Mock()
    orchestrator.investigate.return_value = Mock()

    app.state.investigation_service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    return app, orchestrator


def make_incident():
    return Incident(
        fingerprint="execution-deadline-test",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        started_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
    )


def test_legacy_execution_without_deadline():
    app, orchestrator = make_runtime()
    incident = make_incident()

    result = run_internal_investigation(
        app=app,
        incident=incident,
    )

    assert result is orchestrator.investigate.return_value
    orchestrator.investigate.assert_called_once_with(
        incident=incident,
    )


def test_active_deadline_propagates():
    app, orchestrator = make_runtime()
    clock = FakeClock()

    deadline = InvestigationDeadline.after(
        30,
        clock=clock,
    )

    run_internal_investigation(
        app=app,
        incident=make_incident(),
        deadline=deadline,
    )

    orchestrator.investigate.assert_called_once()


def test_expired_deadline_blocks_orchestration():
    app, orchestrator = make_runtime()
    clock = FakeClock()

    deadline = InvestigationDeadline.after(
        10,
        clock=clock,
    )

    clock.now += 10

    with pytest.raises(InvestigationDeadlineExceeded):
        run_internal_investigation(
            app=app,
            incident=make_incident(),
            deadline=deadline,
        )

    orchestrator.investigate.assert_not_called()


def test_cancelled_deadline_blocks_orchestration():
    app, orchestrator = make_runtime()
    clock = FakeClock()

    deadline = InvestigationDeadline.after(
        30,
        clock=clock,
        cancelled=lambda: True,
    )

    with pytest.raises(InvestigationCancelled):
        run_internal_investigation(
            app=app,
            incident=make_incident(),
            deadline=deadline,
        )

    orchestrator.investigate.assert_not_called()


def test_expiration_during_execution_rejects_result():
    app, orchestrator = make_runtime()
    clock = FakeClock()

    def slow_execution(*, incident):
        del incident
        clock.now += 20
        return Mock()

    orchestrator.investigate.side_effect = slow_execution

    deadline = InvestigationDeadline.after(
        10,
        clock=clock,
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        run_internal_investigation(
            app=app,
            incident=make_incident(),
            deadline=deadline,
        )

    orchestrator.investigate.assert_called_once()
