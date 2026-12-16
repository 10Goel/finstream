"""Regression tests for idle AI-SRE metrics."""

from prometheus_client import CollectorRegistry, generate_latest

from services.ai_sre_agent.observability.metrics import AiSreMetrics


def test_idle_counter_families_are_exposed():
    registry = CollectorRegistry()
    AiSreMetrics(registry=registry)

    output = generate_latest(registry).decode()

    expected = (
        "finstream_ai_sre_model_requests_total",
        "finstream_ai_sre_selection_decisions_total",
        "finstream_ai_sre_retrieval_total",
        "finstream_ai_sre_grounding_failures_total",
    )

    for name in expected:
        assert name in output


def test_idle_counters_have_zero_values():
    registry = CollectorRegistry()
    AiSreMetrics(registry=registry)

    samples = {
        sample.name: [] for metric in registry.collect() for sample in metric.samples
    }

    for metric in registry.collect():
        for sample in metric.samples:
            samples[sample.name].append(sample.value)

    expected = (
        "finstream_ai_sre_model_requests_total",
        "finstream_ai_sre_selection_decisions_total",
        "finstream_ai_sre_retrieval_total",
        "finstream_ai_sre_grounding_failures_total",
    )

    for name in expected:
        assert name in samples
        assert samples[name]
        assert all(value == 0 for value in samples[name])


def test_idle_state_does_not_create_latency_observations():
    registry = CollectorRegistry()
    AiSreMetrics(registry=registry)

    for metric in registry.collect():
        for sample in metric.samples:
            assert not (
                sample.name == "finstream_ai_sre_model_request_duration_seconds_count"
                and sample.value > 0
            )
