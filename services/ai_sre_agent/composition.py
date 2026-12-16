"""Composition of guarded AI-SRE runtime dependencies."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import FastAPI

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.investigation.evidence_collector import (
    EvidenceCollector,
)
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)
from services.ai_sre_agent.observability.provider import (
    ObservedModelProvider,
)
from services.ai_sre_agent.observability.reasoner import (
    ObservedReasoner,
)
from services.ai_sre_agent.observability.retriever import (
    ObservedRetriever,
)
from services.ai_sre_agent.orchestrator import (
    ConstrainedIncidentOrchestrator,
)
from services.ai_sre_agent.reasoning.selector import (
    EvidenceConstrainedReasoner,
)
from services.ai_sre_agent.runtime import create_app
from services.ai_sre_agent.scoped_deadline_provider import ScopedDeadlineModelProvider


@dataclass(frozen=True)
class AiSreRuntimeComponents:
    """References to one composed AI-SRE runtime."""

    app: FastAPI
    metrics: AiSreMetrics
    investigation_service: GuardedInvestigationService
    alert_inbox: SQLiteAlertInbox | None = None


def compose_ai_sre_runtime(
    *,
    collector: EvidenceCollector,
    provider,
    runbook_retriever,
    incident_memory_retriever,
    metrics: AiSreMetrics | None = None,
    alert_inbox: SQLiteAlertInbox | None = None,
    alert_webhook_token: str | None = None,
) -> AiSreRuntimeComponents:
    """Compose guarded investigation and shared observability."""

    shared_metrics = metrics if metrics is not None else AiSreMetrics()

    observed_provider = ObservedModelProvider(
        provider=provider,
        metrics=shared_metrics,
    )

    reasoner = EvidenceConstrainedReasoner(
        provider=ScopedDeadlineModelProvider(
            provider=observed_provider,
        ),
        on_repair=shared_metrics.record_selection_repair,
    )

    observed_reasoner = ObservedReasoner(
        reasoner=reasoner,
        metrics=shared_metrics,
    )

    observed_runbooks = ObservedRetriever(
        retriever=runbook_retriever,
        source="runbook",
        metrics=shared_metrics,
    )

    observed_history = ObservedRetriever(
        retriever=incident_memory_retriever,
        source="history",
        metrics=shared_metrics,
    )

    orchestrator = ConstrainedIncidentOrchestrator(
        collector=collector,
        reasoner=observed_reasoner,
        runbook_retriever=observed_runbooks,
        incident_memory_retriever=observed_history,
    )

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    app = create_app(
        metrics=shared_metrics,
        investigation_service=service,
        alert_inbox=alert_inbox,
        alert_webhook_token=alert_webhook_token,
    )

    return AiSreRuntimeComponents(
        app=app,
        metrics=shared_metrics,
        investigation_service=service,
        alert_inbox=alert_inbox,
    )
