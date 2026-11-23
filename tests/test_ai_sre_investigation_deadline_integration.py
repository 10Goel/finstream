"""Tests for guarded investigation deadline checkpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.models import AlertStatus, Incident


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def make_incident() -> Incident:
    return Incident(
        fingerprint="deadline-integration",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        started_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
    )


def test_no_deadline_preserves_existing_behavior():
    orchestrator = Mock()
    expected = Mock()
    orchestrator.investigate.return_value = expected

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )
    incident = make_incident()

    result = service.investigate(incident=incident)

    assert result is expected
    orchestrator.investigate.assert_called_once_with(
        incident=incident,
    )


def test_active_deadline_allows_investigation():
    clock = FakeClock()
    orchestrator = Mock()
    orchestrator.investigate.return_value = Mock()

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    deadline = InvestigationDeadline.after(
        30,
        clock=clock,
    )

    service.investigate(
        incident=make_incident(),
        deadline=deadline,
    )

    orchestrator.investigate.assert_called_once()


def test_expired_deadline_prevents_execution():
    clock = FakeClock()
    orchestrator = Mock()

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    deadline = InvestigationDeadline.after(
        10,
        clock=clock,
    )

    clock.now += 10

    with pytest.raises(InvestigationDeadlineExceeded):
        service.investigate(
            incident=make_incident(),
            deadline=deadline,
        )

    orchestrator.investigate.assert_not_called()


def test_cancelled_deadline_prevents_execution():
    clock = FakeClock()
    orchestrator = Mock()

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    deadline = InvestigationDeadline.after(
        30,
        clock=clock,
        cancelled=lambda: True,
    )

    with pytest.raises(InvestigationCancelled):
        service.investigate(
            incident=make_incident(),
            deadline=deadline,
        )

    orchestrator.investigate.assert_not_called()


def test_expiration_during_execution_rejects_result():
    clock = FakeClock()
    orchestrator = Mock()

    def slow_investigation(*, incident):
        del incident
        clock.now += 20
        return Mock()

    orchestrator.investigate.side_effect = slow_investigation

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    deadline = InvestigationDeadline.after(
        10,
        clock=clock,
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        service.investigate(
            incident=make_incident(),
            deadline=deadline,
        )

    orchestrator.investigate.assert_called_once()
