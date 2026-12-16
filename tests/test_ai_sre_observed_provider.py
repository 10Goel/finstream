"""Tests for observable AI-SRE model calls."""

import pytest

from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)
from services.ai_sre_agent.observability.provider import (
    ObservedModelProvider,
)
from services.ai_sre_agent.reasoning.provider import (
    ModelProviderError,
)


class FakeProvider:
    def __init__(self, *, result="{}", error=None):
        self.result = result
        self.error = error
        self.calls = 0

    def generate(self, *, system_prompt, user_prompt):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.result


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (None, "success"),
        (ModelProviderError("timed out"), "timeout"),
        (ModelProviderError("HTTP 500"), "error"),
        (RuntimeError("unexpected"), "error"),
    ],
)
def test_observed_provider_records_outcomes(error, expected):
    from prometheus_client import generate_latest

    fake = FakeProvider(error=error)
    metrics = AiSreMetrics()
    provider = ObservedModelProvider(
        provider=fake,
        metrics=metrics,
    )

    if error is not None:
        with pytest.raises(type(error)):
            provider.generate(
                system_prompt="system",
                user_prompt="user",
            )
    else:
        assert (
            provider.generate(
                system_prompt="system",
                user_prompt="user",
            )
            == "{}"
        )

    assert fake.calls == 1

    output = generate_latest(metrics.registry).decode()
    assert (
        f'finstream_ai_sre_model_requests_total{{outcome="{expected}"}} 1.0'
    ) in output


def test_observed_provider_preserves_response():
    fake = FakeProvider(result='{"valid":true}')
    metrics = AiSreMetrics()

    provider = ObservedModelProvider(
        provider=fake,
        metrics=metrics,
    )

    assert (
        provider.generate(
            system_prompt="system",
            user_prompt="user",
        )
        == '{"valid":true}'
    )


class FailingMetrics:
    def record_model_request(self, **kwargs):
        raise RuntimeError("metrics unavailable")


def test_metrics_failure_preserves_model_response():
    provider = ObservedModelProvider(
        provider=FakeProvider(result='{"ok":true}'),
        metrics=FailingMetrics(),
    )

    assert (
        provider.generate(
            system_prompt="system",
            user_prompt="user",
        )
        == '{"ok":true}'
    )


def test_metrics_failure_preserves_model_exception():
    original_error = ModelProviderError("timed out")

    provider = ObservedModelProvider(
        provider=FakeProvider(error=original_error),
        metrics=FailingMetrics(),
    )

    with pytest.raises(ModelProviderError) as exc_info:
        provider.generate(
            system_prompt="system",
            user_prompt="user",
        )

    assert exc_info.value is original_error
