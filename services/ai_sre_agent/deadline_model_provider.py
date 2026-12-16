"""Deadline-bound model invocation without background execution."""

from __future__ import annotations

from typing import Any

from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
)


class DeadlineBoundModelProvider:
    """Enforce a shared investigation deadline per model call."""

    def __init__(
        self,
        *,
        provider: Any,
        deadline: InvestigationDeadline,
    ) -> None:
        if not callable(getattr(provider, "generate", None)):
            raise TypeError("Provider must expose generate().")

        if not isinstance(deadline, InvestigationDeadline):
            raise TypeError("A valid investigation deadline is required.")

        self._provider = provider
        self._deadline = deadline

    def generate(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
    ) -> str:
        """Bound one model request by the remaining deadline."""

        self._deadline.checkpoint()

        remaining = self._deadline.remaining_seconds()

        if remaining <= 0:
            self._deadline.checkpoint()
            raise RuntimeError("Investigation deadline exhausted.")

        result = self._provider.generate(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            timeout_seconds=remaining,
        )

        self._deadline.checkpoint()

        return result
