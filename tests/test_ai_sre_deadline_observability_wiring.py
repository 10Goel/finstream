"""Verify deadline enforcement with model observability."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.deadline_model_provider import (
    DeadlineBoundModelProvider,
)
from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.observability.provider import (
    ObservedModelProvider,
)


def make_stack(now: float, expires_at: float):
    clock = Mock(return_value=now)

    deadline = InvestigationDeadline(
        expires_at=expires_at,
        clock=clock,
    )

    underlying = Mock()
    underlying.generate.return_value = "model response"

    metrics = Mock()

    observed = ObservedModelProvider(
        provider=underlying,
        metrics=metrics,
    )

    bounded = DeadlineBoundModelProvider(
        provider=observed,
        deadline=deadline,
    )

    return bounded, underlying, metrics


def test_remaining_deadline_reaches_underlying_provider():
    bounded, underlying, metrics = make_stack(
        now=100.0,
        expires_at=105.0,
    )

    result = bounded.generate(
        system_prompt="system",
        user_prompt="user",
    )

    assert result == "model response"

    underlying.generate.assert_called_once()

    kwargs = underlying.generate.call_args.kwargs

    assert kwargs["system_prompt"] == "system"
    assert kwargs["user_prompt"] == "user"
    assert kwargs["timeout_seconds"] == pytest.approx(5.0)

    metrics.record_model_request.assert_called_once()


def test_expired_deadline_prevents_model_request():
    bounded, underlying, metrics = make_stack(
        now=105.0,
        expires_at=105.0,
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        bounded.generate(
            system_prompt="system",
            user_prompt="user",
        )

    underlying.generate.assert_not_called()
    metrics.record_model_request.assert_not_called()


def test_short_remaining_budget_is_preserved():
    bounded, underlying, _ = make_stack(
        now=100.0,
        expires_at=100.25,
    )

    bounded.generate(
        system_prompt="system",
        user_prompt="user",
    )

    timeout = underlying.generate.call_args.kwargs["timeout_seconds"]

    assert timeout == pytest.approx(0.25)
