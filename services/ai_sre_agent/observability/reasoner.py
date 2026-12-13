"""Optional observability adapter for AI-SRE selection."""

from __future__ import annotations

import logging
from typing import Any, Protocol

from services.ai_sre_agent.investigation_deadline import InvestigationDeadline
from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)
from services.ai_sre_agent.reasoning.selector import (
    CandidateSelectionOutcome,
)

logger = logging.getLogger(__name__)


class CandidateSelector(Protocol):
    def select(
        self,
        *,
        constraints: Any,
        documentation_context: tuple[Any, ...] = (),
        historical_context: tuple[Any, ...] = (),
        deadline: InvestigationDeadline | None = None,
    ) -> CandidateSelectionOutcome: ...


class ObservedReasoner:
    """Record selection outcomes without modifying reasoning."""

    def __init__(
        self,
        *,
        reasoner: CandidateSelector,
        metrics: AiSreMetrics,
    ) -> None:
        self._reasoner = reasoner
        self._metrics = metrics

    def select(
        self,
        *,
        constraints: Any,
        documentation_context: tuple[Any, ...] = (),
        historical_context: tuple[Any, ...] = (),
        deadline: InvestigationDeadline | None = None,
    ) -> CandidateSelectionOutcome:
        if deadline is not None:
            deadline.checkpoint()

        outcome = self._reasoner.select(
            constraints=constraints,
            documentation_context=documentation_context,
            historical_context=historical_context,
        )

        if deadline is not None:
            deadline.checkpoint()

        decision = "abstain" if outcome.abstained else "select"

        try:
            self._metrics.record_selection_decision(decision)
        except Exception:
            logger.warning(
                "AI-SRE selection metric recording failed.",
                exc_info=True,
            )

        return outcome
