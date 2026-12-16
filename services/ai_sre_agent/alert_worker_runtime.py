"""Explicit durable worker construction from a composed runtime."""

from __future__ import annotations

from services.ai_sre_agent.alert_investigation import (
    GuardedIncidentHandler,
)
from services.ai_sre_agent.alert_worker import DurableAlertWorker
from services.ai_sre_agent.composition import (
    AiSreRuntimeComponents,
)


def create_runtime_alert_worker(
    components: AiSreRuntimeComponents,
    *,
    lease_seconds: float = 300.0,
    investigation_timeout_seconds: float | None = None,
) -> DurableAlertWorker:
    """Construct an explicit, non-starting alert worker."""

    inbox = components.alert_inbox

    if inbox is None:
        raise ValueError("Durable alert worker requires an alert inbox.")

    service = components.investigation_service

    if service is None:
        raise ValueError("Durable alert worker requires an investigation service.")

    handler = GuardedIncidentHandler(
        service=service,
        deadline_seconds=investigation_timeout_seconds,
    )

    if (
        investigation_timeout_seconds is not None
        and investigation_timeout_seconds >= lease_seconds
    ):
        raise ValueError("Investigation timeout must be shorter than the alert lease.")

    return DurableAlertWorker(
        inbox=inbox,
        handler=handler,
        lease_seconds=lease_seconds,
    )
