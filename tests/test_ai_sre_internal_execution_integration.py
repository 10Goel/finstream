"""Real-incident integration tests for internal AI-SRE execution."""

import pytest
from fastapi.testclient import TestClient

from services.ai_sre_agent.execution import (
    run_internal_investigation,
)
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.models import ToolCall, ToolCallStatus
from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)
from services.ai_sre_agent.observability.reasoner import (
    ObservedReasoner,
)
from services.ai_sre_agent.orchestrator import (
    ConstrainedIncidentOrchestrator,
    IncompleteEvidenceError,
)
from services.ai_sre_agent.runtime import create_app
from tests.test_ai_sre_orchestrator import (
    FakeCollector,
    FakeReasoner,
    make_incident,
    successful_collection,
)


def make_guarded_app(*, collector, reasoner, metrics):
    """Build a real orchestrator behind the guarded service."""
    orchestrator = ConstrainedIncidentOrchestrator(
        collector=collector,
        reasoner=reasoner,
    )

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    return create_app(
        metrics=metrics,
        investigation_service=service,
    )


def test_real_incident_executes_and_updates_shared_metrics():
    incident = make_incident()

    collector = FakeCollector(successful_collection(incident))

    underlying_reasoner = FakeReasoner()
    metrics = AiSreMetrics()

    observed_reasoner = ObservedReasoner(
        reasoner=underlying_reasoner,
        metrics=metrics,
    )

    app = make_guarded_app(
        collector=collector,
        reasoner=observed_reasoner,
        metrics=metrics,
    )

    result = run_internal_investigation(
        app=app,
        incident=incident,
    )

    assert result.incident_id == incident.incident_id
    assert result.selection.abstained is True
    assert collector.calls == 1
    assert underlying_reasoner.calls == 1

    assert underlying_reasoner.last_constraints.affected_service == "processor"

    response = TestClient(app).get("/metrics")

    assert response.status_code == 200
    assert (
        'finstream_ai_sre_selection_decisions_total{decision="abstain"} 1.0'
    ) in response.text


def test_failed_diagnostic_blocks_reasoning_via_executor():
    incident = make_incident()
    collection = successful_collection(incident)

    collection.tool_calls.append(
        ToolCall(
            incident_id=incident.incident_id,
            tool="test.failed",
            status=ToolCallStatus.FAILED,
            error="diagnostic unavailable",
        )
    )

    collector = FakeCollector(collection)
    underlying_reasoner = FakeReasoner()
    metrics = AiSreMetrics()

    app = make_guarded_app(
        collector=collector,
        reasoner=ObservedReasoner(
            reasoner=underlying_reasoner,
            metrics=metrics,
        ),
        metrics=metrics,
    )

    with pytest.raises(
        IncompleteEvidenceError,
        match="diagnostic",
    ):
        run_internal_investigation(
            app=app,
            incident=incident,
        )

    assert collector.calls == 1
    assert underlying_reasoner.calls == 0

    # No selection is recorded on this failure path.
    for decision in ("select", "abstain"):
        assert (
            metrics.registry.get_sample_value(
                "finstream_ai_sre_selection_decisions_total",
                {"decision": decision},
            )
            == 0.0
        )


def test_internal_execution_does_not_expose_public_routes():
    incident = make_incident()
    metrics = AiSreMetrics()

    app = make_guarded_app(
        collector=FakeCollector(successful_collection(incident)),
        reasoner=FakeReasoner(),
        metrics=metrics,
    )

    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 200
    assert client.post("/investigate", json={}).status_code == 404
    assert client.post("/remediate", json={}).status_code == 404
