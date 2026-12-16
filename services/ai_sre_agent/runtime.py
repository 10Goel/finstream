"""HTTP runtime foundation for FinStream AI-SRE."""

from __future__ import annotations

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.alert_webhook import (
    create_alert_handler,
)
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.observability.metrics import (
    AiSreMetrics,
)


def create_app(
    *,
    metrics: AiSreMetrics | None = None,
    investigation_service: GuardedInvestigationService | None = None,
    alert_inbox: SQLiteAlertInbox | None = None,
    alert_webhook_token: str | None = None,
) -> FastAPI:
    """Create an isolated AI-SRE HTTP application."""
    registry_metrics = metrics if metrics is not None else AiSreMetrics()

    app = FastAPI(
        title="FinStream AI-SRE",
        description="Guarded AI-SRE runtime and observability.",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    app.state.metrics = registry_metrics
    app.state.investigation_service = investigation_service
    app.state.alert_inbox = alert_inbox

    if alert_webhook_token is not None:
        if alert_inbox is None:
            raise ValueError("Webhook requires a durable alert inbox.")

        app.add_api_route(
            "/internal/alerts",
            create_alert_handler(
                inbox=alert_inbox,
                token=alert_webhook_token,
            ),
            methods=["POST"],
            include_in_schema=False,
        )

    @app.get("/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {
            "status": "healthy",
            "service": "finstream-ai-sre",
        }

    @app.get("/metrics", include_in_schema=False)
    def metrics_endpoint() -> Response:
        return Response(
            content=generate_latest(app.state.metrics.registry),
            media_type=CONTENT_TYPE_LATEST,
        )

    return app
