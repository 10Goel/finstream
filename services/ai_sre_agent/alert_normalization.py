"""Conservative Alertmanager-to-Incident normalization."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from services.ai_sre_agent.models import (
    AlertStatus,
    Incident,
)

_ALERT_SERVICES = {
    "FinStreamHighAPILatency": ("api", "warning"),
    "FinStreamDLQActivity": ("processor", "warning"),
    "FinStreamProducerDeliveryFailures": (
        "producer",
        "critical",
    ),
}

_SERVICE_DOWN_JOBS = {
    "finstream-api": "api",
    "finstream-producer": "producer",
    "finstream-processor": "processor",
}


def _timestamp(value: Any, field: str) -> datetime:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a timestamp.")

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
    except ValueError as exc:
        raise ValueError(
            f"{field} must be an ISO timestamp."
        ) from exc

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must contain a timezone.")

    return parsed.astimezone(timezone.utc)


def normalize_alertmanager_alert(
    alert: dict[str, Any],
) -> Incident | None:
    """Convert one supported alert; ignore unsupported alerts.

    This function does not authorize or execute investigations.
    """

    if not isinstance(alert, dict):
        raise TypeError("Alert must be an object.")

    labels = alert.get("labels")
    if not isinstance(labels, dict):
        raise TypeError("Alert labels must be an object.")

    name = labels.get("alertname")
    if not isinstance(name, str):
        raise TypeError("Invalid alert name.")

    if name == "FinStreamServiceDown":
        job = labels.get("job")
        service = _SERVICE_DOWN_JOBS.get(job)
        severity = "critical"
    else:
        mapping = _ALERT_SERVICES.get(name)
        if mapping is None:
            return None
        service, severity = mapping

    if service is None:
        return None

    if labels.get("severity") != severity:
        raise ValueError("Unexpected alert severity.")

    raw_status = alert.get("status")
    try:
        status = AlertStatus(raw_status)
    except (ValueError, TypeError) as exc:
        raise ValueError("Invalid alert status.") from exc

    fingerprint = alert.get("fingerprint")
    if (
        not isinstance(fingerprint, str)
        or not fingerprint.strip()
        or len(fingerprint) > 256
    ):
        raise ValueError("Invalid alert fingerprint.")

    started_at = _timestamp(
        alert.get("startsAt"),
        "startsAt",
    )

    resolved_at = None
    if status is AlertStatus.RESOLVED:
        resolved_at = _timestamp(
            alert.get("endsAt"),
            "endsAt",
        )
        if resolved_at < started_at:
            raise ValueError(
                "Resolution precedes alert start."
            )

    annotations = alert.get("annotations", {})
    if not isinstance(annotations, dict):
        raise TypeError("Invalid alert annotations.")

    summary = annotations.get("summary")
    if summary is not None:
        if not isinstance(summary, str):
            raise ValueError("Invalid alert summary.")
        summary = summary[:500]

    instance = labels.get("instance")
    if instance is not None:
        if not isinstance(instance, str):
            raise ValueError("Invalid alert instance.")
        instance = instance[:256]

    return Incident(
        fingerprint=fingerprint,
        alert_name=name,
        alert_status=status,
        severity=severity,
        affected_service=service,
        instance=instance,
        summary=summary,
        started_at=started_at,
        resolved_at=resolved_at,
    )
