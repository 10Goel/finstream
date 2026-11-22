"""Tests for the AI-SRE HTTP metrics exporter."""

from urllib.request import urlopen

import pytest

from services.ai_sre_agent.observability.exporter import (
    start_ai_sre_metrics_server,
)
from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)


def test_exporter_serves_live_metrics():
    metrics = AiSreMetrics()
    server, thread = start_ai_sre_metrics_server(
        metrics=metrics,
        port=0,
    )

    try:
        port = server.server_address[1]

        metrics.record_selection_decision("select")
        metrics.record_model_request(
            outcome="success",
            duration_seconds=2.5,
        )

        with urlopen(
            f"http://127.0.0.1:{port}/metrics",
            timeout=5,
        ) as response:
            output = response.read().decode()

        assert (
            'finstream_ai_sre_selection_decisions_total'
            '{decision="select"} 1.0'
        ) in output

        assert (
            'finstream_ai_sre_model_requests_total'
            '{outcome="success"} 1.0'
        ) in output

    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_exporter_rejects_external_binding():
    with pytest.raises(ValueError):
        start_ai_sre_metrics_server(
            metrics=AiSreMetrics(),
            address="0.0.0.0",
        )


def test_exporter_rejects_invalid_port():
    with pytest.raises(ValueError):
        start_ai_sre_metrics_server(
            metrics=AiSreMetrics(),
            port=70000,
        )
