"""Request-scoped investigation deadline propagation.

No background execution, threads, or shared mutable deadlines.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from services.ai_sre_agent.deadline_model_provider import (
    DeadlineBoundModelProvider,
)
from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
)

_ACTIVE_DEADLINE: ContextVar[InvestigationDeadline | None] = ContextVar(
    "finstream_ai_sre_active_deadline",
    default=None,
)


@contextmanager
def investigation_deadline_scope(
    deadline: InvestigationDeadline,
) -> Iterator[None]:
    """Activate a deadline for the current execution context."""

    if not isinstance(deadline, InvestigationDeadline):
        raise TypeError("A valid investigation deadline is required.")

    deadline.checkpoint()

    token = _ACTIVE_DEADLINE.set(deadline)

    try:
        yield
    finally:
        _ACTIVE_DEADLINE.reset(token)


def current_investigation_deadline() -> InvestigationDeadline | None:
    """Return the deadline active in the current execution context."""
    return _ACTIVE_DEADLINE.get()


class ScopedDeadlineModelProvider:
    """Apply the active investigation deadline to model requests."""

    def __init__(self, *, provider: Any) -> None:
        if not callable(getattr(provider, "generate", None)):
            raise TypeError("Provider must expose generate().")

        self._provider = provider

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """Generate using the current execution context."""

        deadline = _ACTIVE_DEADLINE.get()

        if deadline is None:
            return self._provider.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
            )

        bounded = DeadlineBoundModelProvider(
            provider=self._provider,
            deadline=deadline,
        )

        return bounded.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
