"""Regression tests for cooperative evidence-collection deadlines."""

from datetime import datetime, timezone

import pytest

from services.ai_sre_agent.investigation.evidence_collector import (
    EvidenceCollector,
)
from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.models import AlertStatus, Incident


def make_incident():
    return Incident(
        fingerprint="collector-deadline-test",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        started_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
    )


def prepare_collector(monkeypatch, operation):
    collector = object.__new__(EvidenceCollector)

    monkeypatch.setattr(
        collector,
        "_build_plan",
        lambda service: (object(), object()),
    )

    monkeypatch.setattr(
        collector,
        "_execute_step",
        operation,
    )

    return collector


def test_deadline_stops_remaining_diagnostics(monkeypatch):
    now = [100.0]
    calls = []

    def operation(**kwargs):
        calls.append(kwargs)
        now[0] += 11

    collector = prepare_collector(monkeypatch, operation)

    deadline = InvestigationDeadline.after(
        10,
        clock=lambda: now[0],
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        collector.collect(
            incident=make_incident(),
            deadline=deadline,
        )

    assert len(calls) == 1


def test_cancellation_stops_remaining_diagnostics(monkeypatch):
    cancelled = [False]
    calls = []

    def operation(**kwargs):
        calls.append(kwargs)
        cancelled[0] = True

    collector = prepare_collector(monkeypatch, operation)

    deadline = InvestigationDeadline.after(
        30,
        cancelled=lambda: cancelled[0],
    )

    with pytest.raises(InvestigationCancelled):
        collector.collect(
            incident=make_incident(),
            deadline=deadline,
        )

    assert len(calls) == 1


def test_no_deadline_preserves_collection(monkeypatch):
    calls = []

    def operation(**kwargs):
        calls.append(kwargs)

    collector = prepare_collector(monkeypatch, operation)

    incident = make_incident()

    result = collector.collect(
        incident=incident,
    )

    assert len(calls) == 2
    assert result.incident_id == incident.incident_id
