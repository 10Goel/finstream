"""Tests for the AI-SRE HTTP runtime foundation."""

from fastapi.testclient import TestClient

from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)
from services.ai_sre_agent.runtime import create_app


def test_health_endpoint():
    app = create_app()
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "finstream-ai-sre",
    }


def test_metrics_share_the_runtime_registry():
    metrics = AiSreMetrics()
    app = create_app(metrics=metrics)
    client = TestClient(app)

    metrics.record_selection_decision("select")
    metrics.record_selection_repair()

    response = client.get("/metrics")

    assert response.status_code == 200

    assert (
        'finstream_ai_sre_selection_decisions_total{decision="select"} 1.0'
    ) in response.text

    assert ("finstream_ai_sre_selection_repairs_total 1.0") in response.text


def test_runtime_does_not_expose_execution_routes():
    client = TestClient(create_app())

    assert client.post("/investigate", json={}).status_code == 404
    assert client.post("/remediate", json={}).status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_runtime_registries_are_isolated():
    first = TestClient(create_app())
    second = TestClient(create_app())

    first.app.state.metrics.record_selection_repair()

    first_output = first.get("/metrics").text
    second_output = second.get("/metrics").text

    assert ("finstream_ai_sre_selection_repairs_total 1.0") in first_output

    assert ("finstream_ai_sre_selection_repairs_total 0.0") in second_output
