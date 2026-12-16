"""Validated bridge from durable alerts to guarded investigation."""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from services.ai_sre_agent.investigation_deadline import InvestigationDeadline
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.models import AlertStatus, Incident


def reconstruct_incident(document: Mapping[str, Any]) -> Incident:
    """Reconstruct a persisted firing incident without coercing fields."""

    if not isinstance(document, dict):
        raise TypeError("Persisted incident must be an object.")

    expected = {
        "incident_id",
        "fingerprint",
        "alert_name",
        "alert_status",
        "severity",
        "affected_service",
        "instance",
        "summary",
        "started_at",
        "resolved_at",
    }

    if set(document) != expected:
        raise ValueError("Unexpected persisted incident schema.")

    if document["alert_status"] != AlertStatus.FIRING.value:
        raise ValueError("Only firing alerts may be investigated.")

    for name in (
        "incident_id",
        "fingerprint",
        "alert_name",
        "severity",
        "affected_service",
    ):
        value = document[name]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Invalid incident field: {name}")

    for name in ("instance", "summary"):
        value = document[name]
        if value is not None and not isinstance(value, str):
            raise ValueError(f"Invalid incident field: {name}")

    if document["resolved_at"] is not None:
        raise ValueError("Firing incident cannot have resolved_at.")

    raw_started = document["started_at"]
    if not isinstance(raw_started, str):
        raise TypeError("Invalid incident start timestamp.")

    try:
        started_at = datetime.fromisoformat(raw_started)
    except ValueError as exc:
        raise ValueError("Invalid incident start timestamp.") from exc

    if started_at.tzinfo is None or started_at.utcoffset() is None:
        raise ValueError("Incident timestamp must be timezone-aware.")

    incident_id = document["incident_id"]
    if (
        not incident_id.startswith("inc-")
        or len(incident_id) != 36
        or any(character not in "0123456789abcdef" for character in incident_id[4:])
    ):
        raise ValueError("Persisted incident identity mismatch.")

    incident = Incident(
        fingerprint=document["fingerprint"],
        alert_name=document["alert_name"],
        alert_status=AlertStatus.FIRING,
        severity=document["severity"],
        affected_service=document["affected_service"],
        instance=document["instance"],
        summary=document["summary"],
        started_at=started_at,
        resolved_at=None,
        incident_id=document["incident_id"],
    )

    return incident


class GuardedIncidentHandler:
    """Invoke only the existing guarded investigation service."""

    def __init__(
        self,
        *,
        service: GuardedInvestigationService,
        deadline_seconds: float | None = None,
    ) -> None:
        if deadline_seconds is not None and (
            isinstance(deadline_seconds, bool)
            or not isinstance(deadline_seconds, (int, float))
            or not math.isfinite(deadline_seconds)
            or deadline_seconds <= 0
        ):
            raise ValueError("Investigation deadline must be finite and positive.")

        self._service = service
        self._deadline_seconds = deadline_seconds

    def __call__(self, document: dict[str, Any]) -> None:
        incident = reconstruct_incident(document)

        if self._deadline_seconds is None:
            result = self._service.investigate(
                incident=incident,
            )
        else:
            deadline = InvestigationDeadline.after(
                self._deadline_seconds,
            )

            result = self._service.investigate(
                incident=incident,
                deadline=deadline,
            )

        if result is None:
            raise RuntimeError("Investigation returned no result.")
