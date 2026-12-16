"""Integration tests for AI-SRE observability composition."""

import tempfile
from pathlib import Path

from prometheus_client import generate_latest

from scripts.ai_sre_real_grounding_benchmark import make_runner
from services.ai_sre_agent.memory import SQLiteIncidentMemoryStore
from services.ai_sre_agent.observability.metrics import AiSreMetrics
from services.ai_sre_agent.observability.provider import (
    ObservedModelProvider,
)
from services.ai_sre_agent.observability.reasoner import (
    ObservedReasoner,
)
from services.ai_sre_agent.observability.retriever import (
    ObservedRetriever,
)


def test_observed_runner_wiring():
    with tempfile.TemporaryDirectory() as directory:
        store = SQLiteIncidentMemoryStore(Path(directory) / "memory.db")
        metrics = AiSreMetrics()

        runner = make_runner(
            store=store,
            metrics=metrics,
        )

        assert isinstance(runner._reasoner, ObservedReasoner)
        assert isinstance(
            runner._runbook_retriever,
            ObservedRetriever,
        )
        assert isinstance(
            runner._incident_memory_retriever,
            ObservedRetriever,
        )

        retry_provider = runner._reasoner._reasoner._provider

        assert isinstance(
            retry_provider._provider,
            ObservedModelProvider,
        )

        assert runner._reasoner._reasoner._on_repair == metrics.record_selection_repair


def test_plain_runner_remains_uninstrumented():
    with tempfile.TemporaryDirectory() as directory:
        store = SQLiteIncidentMemoryStore(Path(directory) / "memory.db")

        runner = make_runner(store=store)

        assert not isinstance(
            runner._reasoner,
            ObservedReasoner,
        )
        assert not isinstance(
            runner._runbook_retriever,
            ObservedRetriever,
        )


def test_observed_runner_registry_remains_exportable():
    with tempfile.TemporaryDirectory() as directory:
        store = SQLiteIncidentMemoryStore(Path(directory) / "memory.db")
        metrics = AiSreMetrics()

        make_runner(store=store, metrics=metrics)

        output = generate_latest(metrics.registry).decode()

        assert "finstream_ai_sre_selection_repairs_total" in output
        assert "finstream_ai_sre_model_requests" in output
