"""Controlled in-process AI-SRE investigation execution."""

from __future__ import annotations

from fastapi import FastAPI

from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
)
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.models import Incident
from services.ai_sre_agent.orchestrator import (
    ConstrainedInvestigationResult,
)


class InvestigationUnavailableError(RuntimeError):
    """No guarded investigation service is configured."""


def run_internal_investigation(
    *,
    app: FastAPI,
    incident: Incident,
    deadline: InvestigationDeadline | None = None,
) -> ConstrainedInvestigationResult:
    """Invoke the configured guarded orchestrator internally.

    The caller is responsible for authorization, incident
    ingestion, and concurrency control. This function does
    not expose an HTTP endpoint or authorize remediation.
    """
    service = getattr(
        app.state,
        "investigation_service",
        None,
    )

    if not isinstance(
        service,
        GuardedInvestigationService,
    ):
        raise InvestigationUnavailableError(
            "Guarded investigation service is unavailable."
        )

    if not isinstance(incident, Incident):
        raise TypeError("An Incident instance is required.")

    if deadline is None:
        return service.investigate(incident=incident)

    return service.investigate(
        incident=incident,
        deadline=deadline,
    )
