"""Tests for internal AI-SRE investigation delegation."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)
from services.ai_sre_agent.runtime import create_app


class FakeOrchestrator:
    def __init__(self, *, result=None, error=None):
        self.result = result
        self.error = error
        self.incidents = []

    def investigate(self, *, incident):
        self.incidents.append(incident)

        if self.error is not None:
            raise self.error

        return self.result


def test_investigation_delegates_without_changing_result():
    incident = object()
    expected = SimpleNamespace(incident_id="test-incident")

    orchestrator = FakeOrchestrator(result=expected)

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    actual = service.investigate(incident=incident)

    assert actual is expected
    assert orchestrator.incidents == [incident]


def test_investigation_preserves_original_failure():
    incident = object()
    original = RuntimeError("required diagnostics failed")

    orchestrator = FakeOrchestrator(error=original)

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    with pytest.raises(RuntimeError) as exc:
        service.investigate(incident=incident)

    assert exc.value is original
    assert orchestrator.incidents == [incident]


def test_runtime_preserves_injected_dependencies():
    service = GuardedInvestigationService(
        orchestrator=FakeOrchestrator(),
    )
    metrics = AiSreMetrics()

    app = create_app(
        metrics=metrics,
        investigation_service=service,
    )

    assert app.state.investigation_service is service
    assert app.state.metrics is metrics


def test_investigation_is_not_publicly_accessible():
    service = GuardedInvestigationService(
        orchestrator=FakeOrchestrator(),
    )

    client = TestClient(create_app(investigation_service=service))

    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 200

    assert client.post("/investigate", json={}).status_code == 404
    assert client.post("/remediate", json={}).status_code == 404


def test_default_runtime_has_no_investigation_service():
    app = create_app()

    assert app.state.investigation_service is None
