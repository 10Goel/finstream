"""Internal entrypoint for guarded AI-SRE investigations."""

from __future__ import annotations

from contextlib import nullcontext

from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
)
from services.ai_sre_agent.models import Incident
from services.ai_sre_agent.orchestrator import (
    ConstrainedIncidentOrchestrator,
    ConstrainedInvestigationResult,
)
from services.ai_sre_agent.scoped_deadline_provider import investigation_deadline_scope


class GuardedInvestigationService:
    """Delegate investigations to the existing safe orchestrator."""

    def __init__(
        self,
        *,
        orchestrator: ConstrainedIncidentOrchestrator,
    ) -> None:
        self._orchestrator = orchestrator

    def investigate(
        self,
        *,
        incident: Incident,
        deadline: InvestigationDeadline | None = None,
    ) -> ConstrainedInvestigationResult:
        scope = (
            investigation_deadline_scope(deadline)
            if deadline is not None
            else nullcontext()
        )

        with scope:
            if deadline is not None:
                deadline.checkpoint()

            if deadline is not None and isinstance(
                self._orchestrator,
                ConstrainedIncidentOrchestrator,
            ):
                result = self._orchestrator.investigate(
                    incident=incident,
                    deadline=deadline,
                )
            else:
                result = self._orchestrator.investigate(
                    incident=incident,
                )

            if deadline is not None:
                deadline.checkpoint()

            return result
