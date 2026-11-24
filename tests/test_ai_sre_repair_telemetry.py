"""Tests for actual candidate-selection repair telemetry."""

import pytest
from prometheus_client import generate_latest

from services.ai_sre_agent.observability.metrics import AiSreMetrics
from services.ai_sre_agent.reasoning.selector import (
    CandidateSelectionOutputError,
    EvidenceConstrainedReasoner,
)
from tests.test_ai_sre_selector_repair import (
    AlwaysInvalidProvider,
    RepairingProvider,
    make_constraints,
)


def repair_count(metrics):
    output = generate_latest(metrics.registry).decode()
    name = "finstream_ai_sre_selection_repairs_total"

    for line in output.splitlines():
        if line.startswith(name + " "):
            return float(line.split()[-1])

    raise AssertionError("Repair metric missing")


def test_records_one_real_repair_attempt():
    metrics = AiSreMetrics()
    provider = RepairingProvider()

    result = EvidenceConstrainedReasoner(
        provider=provider,
        on_repair=metrics.record_selection_repair,
    ).select(constraints=make_constraints())

    assert result.abstained is False
    assert provider.calls == 2
    assert repair_count(metrics) == 1


def test_counts_both_repairs_when_all_responses_invalid():
    metrics = AiSreMetrics()
    provider = AlwaysInvalidProvider()

    with pytest.raises(CandidateSelectionOutputError):
        EvidenceConstrainedReasoner(
            provider=provider,
            on_repair=metrics.record_selection_repair,
        ).select(constraints=make_constraints())

    assert provider.calls == 3
    assert repair_count(metrics) == 2


def test_broken_metrics_do_not_change_reasoning():
    def broken_recorder():
        raise RuntimeError("metrics unavailable")

    provider = RepairingProvider()

    result = EvidenceConstrainedReasoner(
        provider=provider,
        on_repair=broken_recorder,
    ).select(constraints=make_constraints())

    assert result.abstained is False
    assert provider.calls == 2
