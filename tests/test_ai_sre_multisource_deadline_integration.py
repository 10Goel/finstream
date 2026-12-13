"""Multi-source retrieval and deadline integration contract."""

from datetime import datetime, timezone
from unittest.mock import Mock, patch

import pytest
from fastapi import FastAPI

from services.ai_sre_agent.execution import run_internal_investigation
from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.models import AlertStatus, Incident
from services.ai_sre_agent.orchestrator import (
    ConstrainedIncidentOrchestrator,
)


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_incident():
    return Incident(
        fingerprint="multisource-deadline-test",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        started_at=datetime(2026, 12, 13, tzinfo=timezone.utc),
    )


def make_runtime(incident):
    collection = Mock()
    collection.incident_id = incident.incident_id
    collection.failed_tool_calls = 0
    collection.evidence = ()

    collector = Mock()
    collector.collect.return_value = collection

    reasoner = Mock()
    reasoner.select.return_value = Mock()

    runbooks = Mock()
    history = Mock()

    constraints = Mock()
    constraint_builder = Mock()
    constraint_builder.build.return_value = constraints

    orchestrator = ConstrainedIncidentOrchestrator(
        collector=collector,
        reasoner=reasoner,
        constraint_builder=constraint_builder,
        runbook_retriever=runbooks,
        incident_memory_retriever=history,
    )

    app = FastAPI()
    app.state.investigation_service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    return app, collector, reasoner, runbooks, history, constraints


def test_both_context_channels_reach_reasoner():
    incident = make_incident()

    app, collector, reasoner, runbooks, history, constraints = (
        make_runtime(incident)
    )

    documentation = (Mock(),)
    historical = (Mock(),)

    deadline = InvestigationDeadline.after(30)

    with (
        patch(
            "services.ai_sre_agent.orchestrator."
            "RunbookContextBuilder.build",
            return_value=Mock(evidence=documentation),
        ),
        patch(
            "services.ai_sre_agent.orchestrator."
            "HistoricalContextBuilder.build",
            return_value=Mock(context=historical),
        ),
    ):
        result = run_internal_investigation(
            app=app,
            incident=incident,
            deadline=deadline,
        )

    collector.collect.assert_called_once()
    runbooks.retrieve.assert_called_once_with(incident=incident)
    history.retrieve.assert_called_once_with(incident=incident)

    reasoner.select.assert_called_once_with(
        constraints=constraints,
        documentation_context=documentation,
        historical_context=historical,
        deadline=deadline,
    )

    assert result.incident_id == incident.incident_id
    assert result.documentation_context == documentation
    assert result.historical_context == historical


def test_deadline_expiry_blocks_reasoning_after_collection():
    incident = make_incident()
    clock = FakeClock()

    app, collector, reasoner, runbooks, history, _ = (
        make_runtime(incident)
    )

    def slow_collection(**kwargs):
        clock.now += 20
        return collection

    collection = collector.collect.return_value
    collector.collect.side_effect = slow_collection

    deadline = InvestigationDeadline.after(
        10,
        clock=clock,
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        run_internal_investigation(
            app=app,
            incident=incident,
            deadline=deadline,
        )

    collector.collect.assert_called_once()
    history.retrieve.assert_not_called()
    runbooks.retrieve.assert_not_called()
    reasoner.select.assert_not_called()
