"""Tests for AI-SRE Prometheus metrics."""

import pytest
from prometheus_client import CollectorRegistry, generate_latest

from services.ai_sre_agent.observability.metrics import AiSreMetrics


def test_metrics_export_expected_values():
    registry = CollectorRegistry()
    metrics = AiSreMetrics(registry=registry)

    metrics.record_model_request(
        outcome="success",
        duration_seconds=2.5,
    )
    metrics.record_selection_repair()
    metrics.record_selection_decision("select")
    metrics.record_retrieval(source="runbook", outcome="hit")
    metrics.record_retrieval(source="history", outcome="miss")
    metrics.record_grounding_failure("citation")

    output = generate_latest(registry).decode("utf-8")

    assert (
        'finstream_ai_sre_model_requests_total'
        '{outcome="success"} 1.0'
    ) in output

    assert (
        "finstream_ai_sre_selection_repairs_total 1.0"
    ) in output

    assert (
        'finstream_ai_sre_selection_decisions_total'
        '{decision="select"} 1.0'
    ) in output

    assert (
        'finstream_ai_sre_retrieval_total'
        '{outcome="hit",source="runbook"} 1.0'
    ) in output

    assert (
        "finstream_ai_sre_model_request_duration_seconds_sum"
    ) in output


def test_metrics_reject_unbounded_labels():
    metrics = AiSreMetrics()

    with pytest.raises(ValueError):
        metrics.record_model_request(
            outcome="customer-123",
            duration_seconds=1.0,
        )

    with pytest.raises(ValueError):
        metrics.record_retrieval(
            source="incident-123",
            outcome="hit",
        )

    with pytest.raises(ValueError):
        metrics.record_grounding_failure("arbitrary-error")


@pytest.mark.parametrize(
    "duration",
    [-1.0, float("nan"), float("inf")],
)
def test_metrics_reject_invalid_durations(duration):
    metrics = AiSreMetrics()

    with pytest.raises(ValueError):
        metrics.record_model_request(
            outcome="success",
            duration_seconds=duration,
        )


def test_registry_isolation():
    first = AiSreMetrics()
    second = AiSreMetrics()

    first.record_selection_repair()

    first_output = generate_latest(first.registry).decode()
    second_output = generate_latest(second.registry).decode()

    assert "finstream_ai_sre_selection_repairs_total 1.0" in first_output
    assert "finstream_ai_sre_selection_repairs_total 0.0" in second_output
