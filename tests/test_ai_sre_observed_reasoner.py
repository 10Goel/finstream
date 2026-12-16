"""Tests for observable candidate-selection decisions."""

from types import SimpleNamespace

import pytest
from prometheus_client import generate_latest

from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)
from services.ai_sre_agent.observability.reasoner import (
    ObservedReasoner,
)


class FakeReasoner:
    def __init__(self, outcome=None, error=None):
        self.outcome = outcome
        self.error = error
        self.calls = []

    def select(
        self,
        *,
        constraints,
        documentation_context=(),
        historical_context=(),
    ):
        self.calls.append((constraints, documentation_context, historical_context))

        if self.error is not None:
            raise self.error

        return self.outcome


@pytest.mark.parametrize(
    ("abstained", "decision"),
    [(False, "select"), (True, "abstain")],
)
def test_records_selection_decision(abstained, decision):
    result = SimpleNamespace(abstained=abstained)
    fake = FakeReasoner(outcome=result)
    metrics = AiSreMetrics()

    observed = ObservedReasoner(
        reasoner=fake,
        metrics=metrics,
    )

    constraints = object()
    documentation = (object(),)
    history = (object(),)

    actual = observed.select(
        constraints=constraints,
        documentation_context=documentation,
        historical_context=history,
    )

    assert actual is result
    assert fake.calls == [(constraints, documentation, history)]

    output = generate_latest(metrics.registry).decode()

    assert (
        f'finstream_ai_sre_selection_decisions_total{{decision="{decision}"}} 1.0'
    ) in output


def test_reasoner_error_propagates_without_decision():
    original = RuntimeError("selection unavailable")
    metrics = AiSreMetrics()

    observed = ObservedReasoner(
        reasoner=FakeReasoner(error=original),
        metrics=metrics,
    )

    with pytest.raises(RuntimeError) as exc:
        observed.select(constraints=object())

    assert exc.value is original

    # No selection is recorded on this failure path.
    for decision in ("select", "abstain"):
        assert (
            metrics.registry.get_sample_value(
                "finstream_ai_sre_selection_decisions_total",
                {"decision": decision},
            )
            == 0.0
        )


def test_metrics_failure_preserves_selection():
    class FailingMetrics:
        def record_selection_decision(self, decision):
            raise RuntimeError("metrics unavailable")

    result = SimpleNamespace(abstained=False)

    observed = ObservedReasoner(
        reasoner=FakeReasoner(outcome=result),
        metrics=FailingMetrics(),
    )

    assert observed.select(constraints=object()) is result
