"""Tests for conservative Alertmanager normalization."""

from copy import deepcopy
from datetime import timezone

import pytest

from services.ai_sre_agent.alert_normalization import (
    normalize_alertmanager_alert,
)
from services.ai_sre_agent.models import AlertStatus


def make_alert(
    name="FinStreamServiceDown",
    job="finstream-processor",
    severity="critical",
    status="firing",
):
    return {
        "status": status,
        "labels": {
            "alertname": name,
            "job": job,
            "severity": severity,
            "instance": "processor-metrics:8002",
        },
        "annotations": {
            "summary": "Test operational alert",
        },
        "fingerprint": "test-fingerprint-123",
        "startsAt": "2026-11-03T10:00:00Z",
        "endsAt": "2026-11-03T10:05:00Z",
    }


@pytest.mark.parametrize(
    ("job", "service"),
    [
        ("finstream-api", "api"),
        ("finstream-producer", "producer"),
        ("finstream-processor", "processor"),
    ],
)
def test_service_down_mapping(job, service):
    incident = normalize_alertmanager_alert(
        make_alert(job=job)
    )

    assert incident is not None
    assert incident.affected_service == service
    assert incident.alert_status is AlertStatus.FIRING
    assert incident.started_at.tzinfo == timezone.utc


@pytest.mark.parametrize(
    ("name", "severity", "service"),
    [
        ("FinStreamHighAPILatency", "warning", "api"),
        ("FinStreamDLQActivity", "warning", "processor"),
        (
            "FinStreamProducerDeliveryFailures",
            "critical",
            "producer",
        ),
    ],
)
def test_specific_alert_mapping(name, severity, service):
    incident = normalize_alertmanager_alert(
        make_alert(name=name, severity=severity)
    )

    assert incident is not None
    assert incident.affected_service == service


@pytest.mark.parametrize(
    "job",
    ["finstream-ai-sre", "finstream-kafka", "unknown"],
)
def test_unsupported_jobs_are_ignored(job):
    assert normalize_alertmanager_alert(
        make_alert(job=job)
    ) is None


def test_unknown_alert_is_ignored():
    alert = make_alert(name="UnknownAlert")
    assert normalize_alertmanager_alert(alert) is None


def test_resolved_alert_preserves_resolution_time():
    incident = normalize_alertmanager_alert(
        make_alert(status="resolved")
    )

    assert incident is not None
    assert incident.alert_status is AlertStatus.RESOLVED
    assert incident.resolved_at is not None
    assert incident.resolved_at > incident.started_at


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("fingerprint", ""),
        ("status", "invalid"),
        ("startsAt", "not-a-date"),
    ],
)
def test_invalid_alert_is_rejected(field, value):
    alert = make_alert()
    alert[field] = value

    with pytest.raises(ValueError):
        normalize_alertmanager_alert(alert)


def test_missing_severity_is_rejected():
    alert = make_alert()
    del alert["labels"]["severity"]

    with pytest.raises(ValueError):
        normalize_alertmanager_alert(alert)


def test_naive_timestamp_is_rejected():
    alert = make_alert()
    alert["startsAt"] = "2026-11-03T10:00:00"

    with pytest.raises(ValueError):
        normalize_alertmanager_alert(alert)


def test_resolution_before_start_is_rejected():
    alert = make_alert(status="resolved")
    alert["endsAt"] = "2026-11-03T09:00:00Z"

    with pytest.raises(ValueError):
        normalize_alertmanager_alert(alert)


def test_input_is_not_mutated():
    alert = make_alert()
    original = deepcopy(alert)

    normalize_alertmanager_alert(alert)

    assert alert == original


def test_non_dictionary_alert_is_rejected():
    with pytest.raises(TypeError):
        normalize_alertmanager_alert([])


def test_invalid_labels_type_is_rejected():
    alert = make_alert()
    alert["labels"] = []

    with pytest.raises(TypeError):
        normalize_alertmanager_alert(alert)


def test_invalid_alert_name_type_is_rejected():
    alert = make_alert()
    alert["labels"]["alertname"] = 123

    with pytest.raises(TypeError):
        normalize_alertmanager_alert(alert)


def test_invalid_annotations_type_is_rejected():
    alert = make_alert()
    alert["annotations"] = []

    with pytest.raises(TypeError):
        normalize_alertmanager_alert(alert)
