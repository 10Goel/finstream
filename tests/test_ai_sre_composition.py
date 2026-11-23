"""Tests for AI-SRE runtime composition."""

from unittest.mock import Mock

from fastapi.testclient import TestClient

from services.ai_sre_agent.composition import (
    compose_ai_sre_runtime,
)
from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)


def make_components(metrics=None):
    return compose_ai_sre_runtime(
        collector=Mock(),
        provider=Mock(),
        runbook_retriever=Mock(),
        incident_memory_retriever=Mock(),
        metrics=metrics,
    )


def test_composition_shares_registry():
    supplied = AiSreMetrics()
    runtime = make_components(supplied)

    assert runtime.metrics is supplied
    assert runtime.app.state.metrics is supplied


def test_composition_injects_guarded_service():
    runtime = make_components()

    assert runtime.app.state.investigation_service is runtime.investigation_service


def test_composition_exposes_metrics():
    runtime = make_components()
    client = TestClient(runtime.app)

    runtime.metrics.record_selection_repair()

    response = client.get("/metrics")

    assert response.status_code == 200
    assert ("finstream_ai_sre_selection_repairs_total 1.0") in response.text


def test_composition_has_no_public_execution_route():
    runtime = make_components()
    client = TestClient(runtime.app)

    assert client.get("/health").status_code == 200
    assert client.post("/investigate", json={}).status_code == 404
    assert client.post("/remediate", json={}).status_code == 404


def test_composition_isolates_instances():
    first = make_components()
    second = make_components()

    first.metrics.record_selection_repair()

    first_text = TestClient(first.app).get("/metrics").text
    second_text = TestClient(second.app).get("/metrics").text

    assert ("finstream_ai_sre_selection_repairs_total 1.0") in first_text

    assert ("finstream_ai_sre_selection_repairs_total 0.0") in second_text
