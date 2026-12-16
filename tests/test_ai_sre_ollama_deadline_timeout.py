"""Tests for bounded Ollama request timeout overrides."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.reasoning.ollama import (
    OllamaModelProvider,
)
from services.ai_sre_agent.reasoning.provider import (
    ModelProviderError,
)


def make_provider(opener):
    return OllamaModelProvider(
        base_url="http://127.0.0.1:11434",
        model="qwen3:1.7b",
        timeout_seconds=300.0,
        request_opener=opener,
    )


def invoke(provider, timeout_seconds=None):
    arguments = {
        "system_prompt": "You are a test model.",
        "user_prompt": "Return a test response.",
    }

    if timeout_seconds is not None:
        arguments["timeout_seconds"] = timeout_seconds

    return provider.generate(**arguments)


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        (15.0, 15.0),
        (60.0, 60.0),
        (300.0, 300.0),
        (600.0, 300.0),
    ],
)
def test_effective_timeout_is_bounded(requested, expected):
    opener = Mock(
        side_effect=TimeoutError("simulated timeout"),
    )
    provider = make_provider(opener)

    with pytest.raises(ModelProviderError):
        invoke(provider, timeout_seconds=requested)

    assert opener.call_count == 1
    assert opener.call_args.kwargs["timeout"] == expected


def test_original_timeout_preserved_without_override():
    opener = Mock(
        side_effect=TimeoutError("simulated timeout"),
    )
    provider = make_provider(opener)

    with pytest.raises(ModelProviderError):
        invoke(provider)

    assert opener.call_count == 1
    assert opener.call_args.kwargs["timeout"] == 300.0


@pytest.mark.parametrize(
    "invalid_timeout",
    [
        0,
        -1,
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        False,
        "10",
    ],
)
def test_invalid_timeout_rejected_before_network(
    invalid_timeout,
):
    opener = Mock()
    provider = make_provider(opener)

    with pytest.raises(ValueError):
        invoke(
            provider,
            timeout_seconds=invalid_timeout,
        )

    opener.assert_not_called()
