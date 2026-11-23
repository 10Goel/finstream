"""Tests for guarded durable incident reconstruction."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from services.ai_sre_agent.alert_investigation import (
    GuardedIncidentHandler,
    reconstruct_incident,
)
from services.ai_sre_agent.models import AlertStatus, Incident


def make_document():
    incident = Incident(
        fingerprint="test-fingerprint",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        instance="test-instance",
        summary="High latency",
        started_at=datetime(2026, 11, 9, tzinfo=timezone.utc),
        resolved_at=None,
    )

    return {
        "incident_id": incident.incident_id,
        "fingerprint": incident.fingerprint,
        "alert_name": incident.alert_name,
        "alert_status": incident.alert_status.value,
        "severity": incident.severity,
        "affected_service": incident.affected_service,
        "instance": incident.instance,
        "summary": incident.summary,
        "started_at": incident.started_at.isoformat(),
        "resolved_at": None,
    }


def test_reconstructs_valid_firing_incident():
    document = make_document()

    incident = reconstruct_incident(document)

    assert isinstance(incident, Incident)
    assert incident.incident_id == document["incident_id"]
    assert incident.alert_status is AlertStatus.FIRING


def test_rejects_identity_tampering():
    document = make_document()
    document["incident_id"] = "incorrect"

    with pytest.raises(ValueError, match="identity mismatch"):
        reconstruct_incident(document)


def test_rejects_resolved_alert():
    document = make_document()
    document["alert_status"] = "resolved"

    with pytest.raises(ValueError, match="Only firing"):
        reconstruct_incident(document)


def test_rejects_naive_timestamp():
    document = make_document()
    document["started_at"] = "2026-11-09T00:00:00"

    with pytest.raises(ValueError, match="timezone-aware"):
        reconstruct_incident(document)


def test_rejects_unknown_fields():
    document = make_document()
    document["unexpected"] = "value"

    with pytest.raises(ValueError, match="schema"):
        reconstruct_incident(document)


def test_guarded_service_receives_valid_incident():
    service = Mock()
    service.investigate.return_value = Mock()

    handler = GuardedIncidentHandler(service=service)
    handler(make_document())

    service.investigate.assert_called_once()

    incident = service.investigate.call_args.kwargs["incident"]

    assert isinstance(incident, Incident)
    assert incident.affected_service == "api"


def test_investigation_exception_propagates():
    service = Mock()
    service.investigate.side_effect = RuntimeError("Investigation failed.")

    handler = GuardedIncidentHandler(service=service)

    with pytest.raises(RuntimeError, match="Investigation failed"):
        handler(make_document())


def test_missing_result_is_rejected():
    service = Mock()
    service.investigate.return_value = None

    handler = GuardedIncidentHandler(service=service)

    with pytest.raises(RuntimeError, match="no result"):
        handler(make_document())


def test_invalid_document_never_calls_service():
    service = Mock()
    handler = GuardedIncidentHandler(service=service)

    with pytest.raises(ValueError):
        handler({"unexpected": "data"})

    service.investigate.assert_not_called()
