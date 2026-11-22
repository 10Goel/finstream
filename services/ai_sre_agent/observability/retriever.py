"""Optional telemetry for trusted AI-SRE retrieval."""

from __future__ import annotations

import logging
from typing import Any, Protocol

from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)

logger = logging.getLogger(__name__)

_ALLOWED_SOURCES = frozenset({"runbook", "history"})


class IncidentRetriever(Protocol):
    def retrieve(
        self,
        *,
        incident: Any,
        top_k: int = 3,
    ) -> Any: ...


class ObservedRetriever:
    """Record retrieval outcomes without modifying results."""

    def __init__(
        self,
        *,
        retriever: IncidentRetriever,
        source: str,
        metrics: AiSreMetrics,
    ) -> None:
        if source not in _ALLOWED_SOURCES:
            raise ValueError("Unsupported retrieval source.")

        self._retriever = retriever
        self._source = source
        self._metrics = metrics

    def _record(self, outcome: str) -> None:
        try:
            self._metrics.record_retrieval(
                source=self._source,
                outcome=outcome,
            )
        except Exception:
            logger.warning(
                "AI-SRE retrieval metric recording failed.",
                exc_info=True,
            )

    def retrieve(
        self,
        *,
        incident: Any,
        top_k: int = 3,
    ) -> Any:
        try:
            result = self._retriever.retrieve(
                incident=incident,
                top_k=top_k,
            )
        except Exception:
            self._record("error")
            raise

        self._record("hit" if result.matches else "miss")
        return result
