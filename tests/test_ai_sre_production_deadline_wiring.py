"""Tests for scoped deadline integration in the guarded service."""

from __future__ import annotations

from unittest.mock import Mock, call

import pytest

from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.scoped_deadline_provider import (
    ScopedDeadlineModelProvider,
)


def make_deadline(now=100.0, expires_at=105.0):
    return InvestigationDeadline(
        expires_at=expires_at,
        clock=lambda: now,
    )


def make_provider():
    underlying = Mock()
    underlying.generate.return_value = "model response"

    scoped = ScopedDeadlineModelProvider(
        provider=underlying,
    )

    return scoped, underlying


def generate(provider):
    return provider.generate(
        system_prompt="system",
        user_prompt="user",
    )


def test_deadline_reaches_provider_through_service():
    provider, underlying = make_provider()

    orchestrator = Mock()
    incident = object()

    def investigate(*, incident):
        assert incident is not None
        return generate(provider)

    orchestrator.investigate.side_effect = investigate

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    result = service.investigate(
        incident=incident,
        deadline=make_deadline(),
    )

    assert result == "model response"

    underlying.generate.assert_called_once_with(
        system_prompt="system",
        user_prompt="user",
        timeout_seconds=pytest.approx(5.0),
    )

    orchestrator.investigate.assert_called_once_with(
        incident=incident,
    )


def test_deadline_scope_is_cleared_after_success():
    provider, underlying = make_provider()

    orchestrator = Mock()
    orchestrator.investigate.side_effect = lambda **kwargs: generate(provider)

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    service.investigate(
        incident=object(),
        deadline=make_deadline(),
    )

    generate(provider)

    assert underlying.generate.call_count == 2

    assert underlying.generate.call_args_list[1] == call(
        system_prompt="system",
        user_prompt="user",
    )


def test_expired_deadline_prevents_investigation():
    orchestrator = Mock()

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    deadline = make_deadline(
        now=105.0,
        expires_at=105.0,
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        service.investigate(
            incident=object(),
            deadline=deadline,
        )

    orchestrator.investigate.assert_not_called()


def test_deadline_scope_cleared_on_exception():
    provider, underlying = make_provider()

    orchestrator = Mock()
    orchestrator.investigate.side_effect = RuntimeError(
        "Simulated investigation failure"
    )

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated investigation failure",
    ):
        service.investigate(
            incident=object(),
            deadline=make_deadline(),
        )

    assert generate(provider) == "model response"

    underlying.generate.assert_called_once_with(
        system_prompt="system",
        user_prompt="user",
    )


def test_legacy_execution_without_deadline():
    provider, underlying = make_provider()

    orchestrator = Mock()
    orchestrator.investigate.side_effect = lambda **kwargs: generate(provider)

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    result = service.investigate(
        incident=object(),
    )

    assert result == "model response"

    underlying.generate.assert_called_once_with(
        system_prompt="system",
        user_prompt="user",
    )
