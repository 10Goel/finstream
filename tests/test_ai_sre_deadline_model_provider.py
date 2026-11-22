"""Tests for deadline-bound model requests."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.deadline_model_provider import (
    DeadlineBoundModelProvider,
)
from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)


def make_deadline(clock, seconds=10.0, cancelled=None):
    return InvestigationDeadline.after(
        seconds,
        clock=clock,
        cancelled=cancelled,
    )


def test_remaining_time_is_forwarded():
    current = [100.0]
    clock = lambda: current[0]

    provider = Mock()
    provider.generate.return_value = "response"

    deadline = make_deadline(clock)
    current[0] = 103.0

    adapter = DeadlineBoundModelProvider(
        provider=provider,
        deadline=deadline,
    )

    result = adapter.generate(
        system_prompt="system",
        user_prompt="user",
    )

    assert result == "response"

    provider.generate.assert_called_once_with(
        system_prompt="system",
        user_prompt="user",
        timeout_seconds=7.0,
    )


def test_expired_deadline_prevents_model_call():
    current = [100.0]
    clock = lambda: current[0]

    provider = Mock()
    deadline = make_deadline(clock)

    current[0] = 111.0

    adapter = DeadlineBoundModelProvider(
        provider=provider,
        deadline=deadline,
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        adapter.generate(
            system_prompt="system",
            user_prompt="user",
        )

    provider.generate.assert_not_called()


def test_cancellation_prevents_model_call():
    provider = Mock()

    deadline = make_deadline(
        lambda: 100.0,
        cancelled=lambda: True,
    )

    adapter = DeadlineBoundModelProvider(
        provider=provider,
        deadline=deadline,
    )

    with pytest.raises(InvestigationCancelled):
        adapter.generate(
            system_prompt="system",
            user_prompt="user",
        )

    provider.generate.assert_not_called()


def test_deadline_checked_after_model_response():
    current = [100.0]

    def generate(**kwargs):
        current[0] = 111.0
        return "late-response"

    provider = Mock()
    provider.generate.side_effect = generate

    deadline = make_deadline(lambda: current[0])

    adapter = DeadlineBoundModelProvider(
        provider=provider,
        deadline=deadline,
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        adapter.generate(
            system_prompt="system",
            user_prompt="user",
        )

    provider.generate.assert_called_once()


def test_provider_exception_propagates():
    provider = Mock()
    provider.generate.side_effect = RuntimeError("Provider unavailable.")

    deadline = make_deadline(lambda: 100.0)

    adapter = DeadlineBoundModelProvider(
        provider=provider,
        deadline=deadline,
    )

    with pytest.raises(RuntimeError, match="unavailable"):
        adapter.generate(
            system_prompt="system",
            user_prompt="user",
        )


def test_invalid_dependencies_rejected():
    deadline = make_deadline(lambda: 100.0)

    with pytest.raises(TypeError):
        DeadlineBoundModelProvider(
            provider=object(),
            deadline=deadline,
        )

    with pytest.raises(TypeError):
        DeadlineBoundModelProvider(
            provider=Mock(),
            deadline=None,
        )
