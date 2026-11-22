"""HTTP exporter for a live AI-SRE metrics registry."""

from __future__ import annotations

from prometheus_client import start_http_server

from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)


def start_ai_sre_metrics_server(
    *,
    metrics: AiSreMetrics,
    port: int = 8010,
    address: str = "127.0.0.1",
):
    """Expose the supplied registry within its owning process."""
    if not 0 <= port <= 65535:
        raise ValueError("Invalid metrics port.")

    if address != "127.0.0.1":
        raise ValueError("Metrics exporter must bind to loopback.")

    return start_http_server(
        port=port,
        addr=address,
        registry=metrics.registry,
    )
