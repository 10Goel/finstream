"""Timeout forwarding tests for the observed model provider."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.observability.provider import (
    ObservedModelProvider,
)


class TimeoutCapableProvider:
    def __init__(self):
        self.calls = []

    def generate(
        self,
        *,
        system_prompt,
        user_prompt,
        timeout_seconds=None,
    ):
        self.calls.append(
            {
                "system_prompt": system_prompt,
                "user_prompt": user_prompt,
                "timeout_seconds": timeout_seconds,
            }
        )
        return "test-response"


class LegacyProvider:
    def __init__(self):
        self.calls = 0

    def generate(self, *, system_prompt, user_prompt):
        self.calls += 1
        return "legacy-response"


def test_timeout_forwarded_to_capable_provider():
    provider = TimeoutCapableProvider()
    metrics = Mock()

    observed = ObservedModelProvider(
        provider=provider,
        metrics=metrics,
    )

    result = observed.generate(
        system_prompt="system",
        user_prompt="user",
        timeout_seconds=12.5,
    )

    assert result == "test-response"
    assert provider.calls == [
        {
            "system_prompt": "system",
            "user_prompt": "user",
            "timeout_seconds": 12.5,
        }
    ]

    metrics.record_model_request.assert_called_once()


def test_default_call_preserves_legacy_provider():
    provider = LegacyProvider()
    metrics = Mock()

    observed = ObservedModelProvider(
        provider=provider,
        metrics=metrics,
    )

    result = observed.generate(
        system_prompt="system",
        user_prompt="user",
    )

    assert result == "legacy-response"
    assert provider.calls == 1
    metrics.record_model_request.assert_called_once()


def test_unsupported_timeout_fails_closed():
    provider = LegacyProvider()
    metrics = Mock()

    observed = ObservedModelProvider(
        provider=provider,
        metrics=metrics,
    )

    with pytest.raises(
        TypeError,
        match="does not support",
    ):
        observed.generate(
            system_prompt="system",
            user_prompt="user",
            timeout_seconds=10.0,
        )

    assert provider.calls == 0
    metrics.record_model_request.assert_called_once()

    assert metrics.record_model_request.call_args.kwargs["outcome"] == "error"


def test_provider_failure_still_records_error():
    provider = TimeoutCapableProvider()
    metrics = Mock()

    def fail(*, system_prompt, user_prompt, timeout_seconds=None):
        raise RuntimeError("Simulated provider failure.")

    provider.generate = fail

    observed = ObservedModelProvider(
        provider=provider,
        metrics=metrics,
    )

    with pytest.raises(RuntimeError, match="Simulated"):
        observed.generate(
            system_prompt="system",
            user_prompt="user",
            timeout_seconds=5.0,
        )

    assert metrics.record_model_request.call_args.kwargs["outcome"] == "error"
