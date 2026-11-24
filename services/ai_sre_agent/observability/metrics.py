"""Low-cardinality Prometheus instrumentation for FinStream AI-SRE."""

from __future__ import annotations

import math

from prometheus_client import CollectorRegistry, Counter, Histogram


class AiSreMetrics:
    """Own a set of AI-SRE metrics in an explicit registry."""

    def __init__(
        self,
        registry: CollectorRegistry | None = None,
    ) -> None:
        self.registry = registry if registry is not None else CollectorRegistry()

        self.model_requests = Counter(
            "finstream_ai_sre_model_requests_total",
            "AI-SRE model requests by outcome.",
            ["outcome"],
            registry=self.registry,
        )

        self.model_duration = Histogram(
            "finstream_ai_sre_model_request_duration_seconds",
            "AI-SRE model request wall-clock duration.",
            ["outcome"],
            buckets=(
                1,
                5,
                10,
                30,
                60,
                120,
                180,
                300,
                600,
                float("inf"),
            ),
            registry=self.registry,
        )

        self.selection_repairs = Counter(
            "finstream_ai_sre_selection_repairs_total",
            "AI-SRE candidate-selection repair attempts.",
            registry=self.registry,
        )

        self.selection_decisions = Counter(
            "finstream_ai_sre_selection_decisions_total",
            "AI-SRE selection decisions.",
            ["decision"],
            registry=self.registry,
        )

        self.retrievals = Counter(
            "finstream_ai_sre_retrieval_total",
            "AI-SRE contextual retrieval operations.",
            ["source", "outcome"],
            registry=self.registry,
        )

        self.grounding_failures = Counter(
            "finstream_ai_sre_grounding_failures_total",
            "AI-SRE grounding validation failures.",
            ["category"],
            registry=self.registry,
        )

        # Initialize bounded label combinations for idle dashboards.
        # Do not initialize latency histogram observations.
        self._initialize_idle_counters()

    def _initialize_idle_counters(self) -> None:
        """Expose zero-valued counters before the first event."""
        for outcome in ("success", "error", "timeout"):
            self.model_requests.labels(outcome=outcome).inc(0)

        for decision in ("select", "abstain"):
            self.selection_decisions.labels(decision=decision).inc(0)

        for source in ("runbook", "history"):
            for outcome in ("hit", "miss", "error"):
                self.retrievals.labels(
                    source=source,
                    outcome=outcome,
                ).inc(0)

        for category in (
            "schema",
            "citation",
            "evidence",
            "namespace",
            "other",
        ):
            self.grounding_failures.labels(category=category).inc(0)

    @staticmethod
    def _require_allowed(value: str, allowed: frozenset[str]) -> None:
        if value not in allowed:
            raise ValueError("Unsupported AI-SRE metric label.")

    def record_model_request(
        self,
        *,
        outcome: str,
        duration_seconds: float,
    ) -> None:
        self._require_allowed(
            outcome,
            frozenset({"success", "error", "timeout"}),
        )
        if not math.isfinite(duration_seconds) or duration_seconds < 0:
            raise ValueError("Invalid model request duration.")

        self.model_requests.labels(outcome=outcome).inc()
        self.model_duration.labels(outcome=outcome).observe(duration_seconds)

    def record_selection_repair(self) -> None:
        self.selection_repairs.inc()

    def record_selection_decision(self, decision: str) -> None:
        self._require_allowed(
            decision,
            frozenset({"select", "abstain"}),
        )
        self.selection_decisions.labels(decision=decision).inc()

    def record_retrieval(
        self,
        *,
        source: str,
        outcome: str,
    ) -> None:
        self._require_allowed(
            source,
            frozenset({"runbook", "history"}),
        )
        self._require_allowed(
            outcome,
            frozenset({"hit", "miss", "error"}),
        )
        self.retrievals.labels(
            source=source,
            outcome=outcome,
        ).inc()

    def record_grounding_failure(self, category: str) -> None:
        self._require_allowed(
            category,
            frozenset(
                {
                    "schema",
                    "citation",
                    "evidence",
                    "namespace",
                    "other",
                }
            ),
        )
        self.grounding_failures.labels(category=category).inc()
