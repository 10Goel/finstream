"""Validated configuration for explicit AI-SRE worker execution."""

from __future__ import annotations

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AlertWorkerSettings:
    """Limits for a manually invoked durable alert worker."""

    max_items: int = 10
    lease_seconds: float = 300.0
    investigation_timeout_seconds: float = 180.0

    def __post_init__(self) -> None:
        if (
            isinstance(self.max_items, bool)
            or not isinstance(self.max_items, int)
            or not 1 <= self.max_items <= 100
        ):
            raise ValueError("max_items must be between 1 and 100.")

        for name, value, maximum in (
            ("lease_seconds", self.lease_seconds, 3600.0),
            (
                "investigation_timeout_seconds",
                self.investigation_timeout_seconds,
                3600.0,
            ),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not 0 < value <= maximum
            ):
                raise ValueError(
                    f"{name} must be finite, positive, and at most {maximum} seconds."
                )


def load_alert_worker_settings(
    environ: Mapping[str, str] | None = None,
) -> AlertWorkerSettings:
    """Read optional worker settings and reject invalid values."""

    source = os.environ if environ is None else environ

    def integer(name: str, default: int) -> int:
        raw = source.get(name)

        if raw is None:
            return default

        if not isinstance(raw, str):
            raise TypeError(f"Invalid {name}.")

        value = raw.strip()

        if not value or not value.isascii() or not value.isdecimal():
            raise ValueError(f"Invalid {name}.")

        return int(value)

    def duration(name: str, default: float) -> float:
        raw = source.get(name)

        if raw is None:
            return default

        if not isinstance(raw, str) or not raw.strip():
            raise ValueError(f"Invalid {name}.")

        try:
            value = float(raw.strip())
        except ValueError as exc:
            raise ValueError(f"Invalid {name}.") from exc

        if not math.isfinite(value):
            raise ValueError(f"Invalid {name}.")

        return value

    return AlertWorkerSettings(
        max_items=integer(
            "FINSTREAM_AI_SRE_WORKER_MAX_ITEMS",
            10,
        ),
        lease_seconds=duration(
            "FINSTREAM_AI_SRE_WORKER_LEASE_SECONDS",
            300.0,
        ),
        investigation_timeout_seconds=duration(
            "FINSTREAM_AI_SRE_INVESTIGATION_TIMEOUT_SECONDS",
            180.0,
        ),
    )
