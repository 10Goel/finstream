"""Bound diagnostic request timeouts by the active investigation deadline."""

from __future__ import annotations

import math

from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
)


def effective_diagnostic_timeout(
    configured_seconds: float,
    *,
    deadline: InvestigationDeadline | None = None,
) -> float:
    """Return a positive timeout within the remaining deadline budget.

    When no deadline is supplied, preserve the configured timeout.
    This does not itself interrupt an in-flight blocking operation.
    """
    if (
        isinstance(configured_seconds, bool)
        or not isinstance(configured_seconds, (int, float))
        or not math.isfinite(configured_seconds)
        or configured_seconds <= 0
    ):
        raise ValueError("Diagnostic timeout must be finite and positive.")

    if deadline is None:
        return float(configured_seconds)

    deadline.checkpoint()

    remaining = deadline.remaining_seconds()
    timeout = min(float(configured_seconds), remaining)

    # Check again before allowing a transport operation to start.
    deadline.checkpoint()

    if timeout <= 0:
        deadline.checkpoint()

    return timeout
