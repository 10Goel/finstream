"""Monotonic deadline and cooperative cancellation contract."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field


class InvestigationDeadlineExceeded(RuntimeError):
    """The investigation exceeded its execution deadline."""


class InvestigationCancelled(RuntimeError):
    """The investigation was explicitly cancelled."""


@dataclass(frozen=True, slots=True)
class InvestigationDeadline:
    """A bounded deadline using a monotonic clock.

    This class does not start threads, timers, or workers.
    Checkpoints must be invoked explicitly by callers.
    """

    expires_at: float
    clock: Callable[[], float] = field(
        default=time.monotonic,
        repr=False,
        compare=False,
    )
    cancelled: Callable[[], bool] | None = field(
        default=None,
        repr=False,
        compare=False,
    )

    @classmethod
    def after(
        cls,
        seconds: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        cancelled: Callable[[], bool] | None = None,
    ) -> InvestigationDeadline:
        """Construct a deadline with a validated duration."""
        if (
            isinstance(seconds, bool)
            or not isinstance(seconds, (int, float))
            or not math.isfinite(seconds)
            or seconds <= 0
        ):
            raise ValueError("Deadline duration must be finite and positive.")

        if not callable(clock):
            raise TypeError("Clock must be callable.")

        if cancelled is not None and not callable(cancelled):
            raise TypeError("Cancellation callback must be callable.")

        now = clock()

        if not math.isfinite(now):
            raise ValueError("Clock returned a nonfinite value.")

        expires_at = now + seconds

        if not math.isfinite(expires_at) or expires_at <= now:
            raise ValueError("Invalid deadline expiration.")

        return cls(
            expires_at=expires_at,
            clock=clock,
            cancelled=cancelled,
        )

    def remaining_seconds(self) -> float:
        """Return the remaining execution budget."""
        now = self.clock()

        if not math.isfinite(now):
            raise ValueError("Clock returned a nonfinite value.")

        return max(0.0, self.expires_at - now)

    def checkpoint(self) -> None:
        """Reject cancellation or an expired deadline."""
        if self.cancelled is not None and self.cancelled():
            raise InvestigationCancelled("Investigation was cancelled.")

        if self.remaining_seconds() <= 0:
            raise InvestigationDeadlineExceeded("Investigation deadline exceeded.")
