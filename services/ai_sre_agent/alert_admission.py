"""Bounded, in-memory admission for AI-SRE alerts."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from services.ai_sre_agent.alert_normalization import (
    normalize_alertmanager_alert,
)
from services.ai_sre_agent.models import AlertStatus, Incident


class AdmissionCapacityError(RuntimeError):
    """The admission gate has reached its capacity."""


class AlertAdmissionGate:
    """Validate alerts and admit unique firing incidents.

    This component does not execute investigations.
    Deduplication is process-local and time-bounded.
    """

    def __init__(
        self,
        *,
        max_alerts: int = 32,
        max_seen: int = 1024,
        ttl_seconds: float = 3600,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_alerts < 1 or max_seen < 1:
            raise ValueError("Capacity must be positive.")
        if ttl_seconds <= 0:
            raise ValueError("TTL must be positive.")

        self._max_alerts = max_alerts
        self._max_seen = max_seen
        self._ttl = ttl_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._seen: dict[tuple[str, object], float] = {}

    def admit(
        self,
        payload: dict[str, Any],
    ) -> tuple[Incident, ...]:
        """Return newly admitted firing incidents only."""

        if not isinstance(payload, dict):
            raise TypeError("Payload must be an object.")

        if payload.get("version") != "4":
            raise ValueError("Unsupported Alertmanager payload version.")

        alerts = payload.get("alerts")

        if not isinstance(alerts, list):
            raise TypeError("Alerts must be a list.")

        if len(alerts) > self._max_alerts:
            raise AdmissionCapacityError("Alert batch exceeds configured limit.")

        # Validate the complete batch before changing state.
        normalized = tuple(normalize_alertmanager_alert(alert) for alert in alerts)

        with self._lock:
            now = self._clock()

            active = {key: expiry for key, expiry in self._seen.items() if expiry > now}

            admitted: list[Incident] = []

            for incident in normalized:
                if incident is None:
                    continue

                if incident.alert_status is not AlertStatus.FIRING:
                    continue

                key = (
                    incident.fingerprint,
                    incident.started_at,
                )

                if key in active:
                    continue

                if len(active) >= self._max_seen:
                    raise AdmissionCapacityError("Deduplication capacity exhausted.")

                active[key] = now + self._ttl
                admitted.append(incident)

            self._seen = active

            return tuple(admitted)
