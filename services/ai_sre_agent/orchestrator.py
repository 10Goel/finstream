"""Safe orchestration for FinStream evidence-constrained AI-SRE."""

from __future__ import annotations

from dataclasses import dataclass

from services.ai_sre_agent.investigation.evidence_collector import (
    EvidenceCollectionResult,
    EvidenceCollector,
)
from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
)
from services.ai_sre_agent.memory import (
    DeterministicIncidentMemoryRetriever,
    HistoricalContextBuilder,
    HistoricalIncidentContext,
    HistoricalIncidentRetrievalResult,
)
from services.ai_sre_agent.models import (
    Evidence,
    Incident,
)
from services.ai_sre_agent.reasoning.constraints import (
    EvidenceConstraintBuilder,
    ReasoningConstraints,
)
from services.ai_sre_agent.reasoning.selector import (
    CandidateSelectionOutcome,
    EvidenceConstrainedReasoner,
)
from services.ai_sre_agent.retrieval import (
    DeterministicRunbookRetriever,
    RunbookContextBuilder,
    RunbookRetrievalResult,
)


class AiSreOrchestrationError(RuntimeError):
    """Base error for constrained AI-SRE orchestration."""


class IncompleteEvidenceError(AiSreOrchestrationError):
    """Required diagnostics did not complete successfully."""


@dataclass(frozen=True, slots=True)
class ConstrainedInvestigationResult:
    """Complete result of one constrained AI-SRE investigation."""

    incident_id: str
    evidence_collection: EvidenceCollectionResult
    constraints: ReasoningConstraints
    selection: CandidateSelectionOutcome

    runbook_retrieval: RunbookRetrievalResult | None = None

    documentation_context: tuple[Evidence, ...] = ()

    historical_retrieval: HistoricalIncidentRetrievalResult | None = None

    historical_context: tuple[HistoricalIncidentContext, ...] = ()


class ConstrainedIncidentOrchestrator:
    """Run evidence collection and constrained AI reasoning safely."""

    def __init__(
        self,
        *,
        collector: EvidenceCollector,
        reasoner: EvidenceConstrainedReasoner,
        constraint_builder: type[EvidenceConstraintBuilder] = EvidenceConstraintBuilder,
        runbook_retriever: (DeterministicRunbookRetriever | None) = None,
        incident_memory_retriever: (DeterministicIncidentMemoryRetriever | None) = None,
    ) -> None:
        self._collector = collector
        self._reasoner = reasoner
        self._constraint_builder = constraint_builder
        self._runbook_retriever = runbook_retriever
        self._incident_memory_retriever = incident_memory_retriever

    def investigate(
        self,
        *,
        incident: Incident,
        deadline: InvestigationDeadline | None = None,
    ) -> ConstrainedInvestigationResult:
        """Investigate one incident using guarded AI reasoning."""
        if deadline is not None:
            deadline.checkpoint()

        collection_kwargs = {"deadline": deadline} if deadline is not None else {}

        collection = self._collector.collect(
            incident=incident,
            **collection_kwargs,
        )

        if deadline is not None:
            deadline.checkpoint()

        if collection.incident_id != incident.incident_id:
            raise AiSreOrchestrationError(
                "Evidence collection returned a different incident ID."
            )

        if collection.failed_tool_calls:
            raise IncompleteEvidenceError(
                "AI reasoning blocked because "
                f"{collection.failed_tool_calls} diagnostic "
                "tool call(s) failed."
            )

        # Live operational evidence is converted into deterministic
        # reasoning constraints BEFORE historical context is retrieved.
        #
        # Historical memory therefore cannot create, remove, or modify
        # the candidate hypotheses produced from current observations.
        if deadline is not None:
            deadline.checkpoint()

        constraints = self._constraint_builder.build(
            incident=incident,
            evidence=collection.evidence,
        )

        if deadline is not None:
            deadline.checkpoint()

        historical_retrieval = None
        historical_context: tuple[HistoricalIncidentContext, ...] = ()

        if self._incident_memory_retriever is not None:
            historical_retrieval = self._incident_memory_retriever.retrieve(
                incident=incident
            )

            if deadline is not None:
                deadline.checkpoint()

            historical_bundle = HistoricalContextBuilder.build(
                incident=incident,
                retrieval=(historical_retrieval),
            )

            historical_context = historical_bundle.context

        if deadline is not None:
            deadline.checkpoint()

        runbook_retrieval = None
        documentation_context: tuple[Evidence, ...] = ()

        if self._runbook_retriever is not None:
            runbook_retrieval = self._runbook_retriever.retrieve(incident=incident)

            if deadline is not None:
                deadline.checkpoint()

            context_bundle = RunbookContextBuilder.build(
                incident=incident,
                retrieval=runbook_retrieval,
            )

            documentation_context = context_bundle.evidence

        # Candidate generation is already complete before either
        # reference-only context channel reaches the model.
        #
        # documentation_context:
        #   approved procedural/reference information only.
        #
        # historical_context:
        #   finalized precedent only; never current-state evidence
        #   and never execution authority.
        if deadline is not None:
            deadline.checkpoint()

        deadline_kwargs = {"deadline": deadline} if deadline is not None else {}

        selection = self._reasoner.select(
            constraints=constraints,
            documentation_context=(documentation_context),
            historical_context=(historical_context),
            **deadline_kwargs,
        )

        if deadline is not None:
            deadline.checkpoint()

        return ConstrainedInvestigationResult(
            incident_id=incident.incident_id,
            evidence_collection=collection,
            constraints=constraints,
            selection=selection,
            runbook_retrieval=runbook_retrieval,
            documentation_context=(documentation_context),
            historical_retrieval=(historical_retrieval),
            historical_context=(historical_context),
        )
