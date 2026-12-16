"""Tests for observable runbook and history retrieval."""

from types import SimpleNamespace

import pytest
from prometheus_client import generate_latest

from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)
from services.ai_sre_agent.observability.retriever import (
    ObservedRetriever,
)


class FakeRetriever:
    def __init__(self, *, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = []

    def retrieve(self, *, incident, top_k=3):
        self.calls.append((incident, top_k))

        if self.error is not None:
            raise self.error

        return self.result


@pytest.mark.parametrize(
    ("source", "matches", "expected"),
    [
        ("runbook", (object(),), "hit"),
        ("runbook", (), "miss"),
        ("history", (object(),), "hit"),
        ("history", (), "miss"),
    ],
)
def test_retrieval_outcomes(source, matches, expected):
    result = SimpleNamespace(matches=matches)
    fake = FakeRetriever(result=result)
    metrics = AiSreMetrics()

    observed = ObservedRetriever(
        retriever=fake,
        source=source,
        metrics=metrics,
    )

    incident = object()

    actual = observed.retrieve(
        incident=incident,
        top_k=2,
    )

    assert actual is result
    assert fake.calls == [(incident, 2)]

    output = generate_latest(metrics.registry).decode()

    assert (
        "finstream_ai_sre_retrieval_total"
        f'{{outcome="{expected}",source="{source}"}} 1.0'
    ) in output


def test_retrieval_error_is_recorded_and_propagated():
    original = RuntimeError("retrieval failed")
    metrics = AiSreMetrics()

    observed = ObservedRetriever(
        retriever=FakeRetriever(error=original),
        source="history",
        metrics=metrics,
    )

    with pytest.raises(RuntimeError) as exc:
        observed.retrieve(incident=object())

    assert exc.value is original

    output = generate_latest(metrics.registry).decode()

    assert (
        'finstream_ai_sre_retrieval_total{outcome="error",source="history"} 1.0'
    ) in output


def test_metric_failure_does_not_change_result():
    class BrokenMetrics:
        def record_retrieval(self, **kwargs):
            raise RuntimeError("metrics unavailable")

    result = SimpleNamespace(matches=())

    observed = ObservedRetriever(
        retriever=FakeRetriever(result=result),
        source="runbook",
        metrics=BrokenMetrics(),
    )

    assert observed.retrieve(incident=object()) is result


def test_invalid_source_is_rejected():
    with pytest.raises(ValueError):
        ObservedRetriever(
            retriever=FakeRetriever(),
            source="incident-id-123",
            metrics=AiSreMetrics(),
        )
