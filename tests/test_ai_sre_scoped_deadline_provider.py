"""Tests for request-scoped model deadline propagation."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.scoped_deadline_provider import (
    ScopedDeadlineModelProvider,
    investigation_deadline_scope,
)


def make_deadline(now, expires_at):
    return InvestigationDeadline(
        expires_at=expires_at,
        clock=lambda: now,
    )


def make_provider():
    underlying = Mock()
    underlying.generate.return_value = "response"

    provider = ScopedDeadlineModelProvider(
        provider=underlying,
    )

    return provider, underlying


def generate(provider):
    return provider.generate(
        system_prompt="system",
        user_prompt="user",
    )


def test_legacy_execution_without_deadline():
    provider, underlying = make_provider()

    assert generate(provider) == "response"

    underlying.generate.assert_called_once_with(
        system_prompt="system",
        user_prompt="user",
    )


def test_active_deadline_is_forwarded():
    provider, underlying = make_provider()

    deadline = make_deadline(
        now=100.0,
        expires_at=105.0,
    )

    with investigation_deadline_scope(deadline):
        assert generate(provider) == "response"

    underlying.generate.assert_called_once_with(
        system_prompt="system",
        user_prompt="user",
        timeout_seconds=pytest.approx(5.0),
    )


def test_expired_deadline_blocks_generation():
    provider, underlying = make_provider()

    deadline = make_deadline(
        now=105.0,
        expires_at=105.0,
    )

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        generate(provider)

    underlying.generate.assert_not_called()


def test_scope_restores_legacy_behavior():
    provider, underlying = make_provider()

    deadline = make_deadline(
        now=100.0,
        expires_at=105.0,
    )

    with investigation_deadline_scope(deadline):
        generate(provider)

    underlying.generate.reset_mock()

    generate(provider)

    underlying.generate.assert_called_once_with(
        system_prompt="system",
        user_prompt="user",
    )


def test_nested_scopes_restore_outer_deadline():
    provider, underlying = make_provider()

    outer = make_deadline(100.0, 110.0)
    inner = make_deadline(100.0, 102.0)

    with investigation_deadline_scope(outer):
        generate(provider)

        with investigation_deadline_scope(inner):
            generate(provider)

        generate(provider)

    timeouts = [
        call.kwargs["timeout_seconds"] for call in underlying.generate.call_args_list
    ]

    assert timeouts == pytest.approx([10.0, 2.0, 10.0])


def test_exception_restores_execution_context():
    provider, underlying = make_provider()

    deadline = make_deadline(100.0, 110.0)

    with (
        pytest.raises(RuntimeError, match="simulated"),
        investigation_deadline_scope(deadline),
    ):
        raise RuntimeError("simulated")

    generate(provider)

    underlying.generate.assert_called_once_with(
        system_prompt="system",
        user_prompt="user",
    )


def test_invalid_provider_is_rejected():
    with pytest.raises(TypeError):
        ScopedDeadlineModelProvider(
            provider=object(),
        )


def test_invalid_scope_deadline_is_rejected():
    with pytest.raises(TypeError), investigation_deadline_scope(None):
        pass
