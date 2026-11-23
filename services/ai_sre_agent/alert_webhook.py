"""Authenticated, bounded Alertmanager webhook ingestion."""

from __future__ import annotations

import json
import secrets
import sqlite3

from fastapi import HTTPException, Request
from starlette.concurrency import run_in_threadpool

from services.ai_sre_agent.alert_inbox import (
    AlertInboxFullError,
    SQLiteAlertInbox,
)
from services.ai_sre_agent.alert_normalization import (
    normalize_alertmanager_alert,
)

MAX_BODY_BYTES = 1024 * 1024
MAX_ALERTS = 128


def create_alert_handler(
    *,
    inbox: SQLiteAlertInbox,
    token: str,
):
    """Create an authenticated, persistence-only handler."""

    if not isinstance(token, str) or len(token) < 32:
        raise ValueError("Webhook token must contain at least 32 characters.")

    expected = f"Bearer {token}"

    async def receive_alerts(request: Request) -> dict[str, int]:
        supplied = request.headers.get("authorization", "")

        if not secrets.compare_digest(supplied, expected):
            raise HTTPException(
                status_code=401,
                detail="Unauthorized.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        content_type = (
            request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        )

        if content_type != "application/json":
            raise HTTPException(
                status_code=415,
                detail="JSON content type required.",
            )

        declared_length = request.headers.get("content-length")
        if declared_length is not None:
            try:
                length = int(declared_length)
            except ValueError as exc:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid content length.",
                ) from exc

            if length < 0:
                raise HTTPException(
                    status_code=400,
                    detail="Invalid content length.",
                )

            if length > MAX_BODY_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail="Request too large.",
                )

        body = bytearray()

        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BODY_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail="Request too large.",
                )
            body.extend(chunk)

        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError) as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid JSON.",
            ) from exc

        if not isinstance(payload, dict):
            raise HTTPException(
                status_code=400,
                detail="Payload must be an object.",
            )

        if payload.get("version") != "4":
            raise HTTPException(
                status_code=400,
                detail="Unsupported Alertmanager version.",
            )

        truncated = payload.get("truncatedAlerts", 0)

        if type(truncated) is not int or truncated < 0:
            raise HTTPException(
                status_code=400,
                detail="Invalid truncatedAlerts value.",
            )

        if truncated > 0:
            raise HTTPException(
                status_code=503,
                detail="Incomplete Alertmanager notification.",
                headers={"Retry-After": "10"},
            )

        alerts = payload.get("alerts")

        if not isinstance(alerts, list):
            raise HTTPException(
                status_code=400,
                detail="Alerts must be a list.",
            )

        if len(alerts) > MAX_ALERTS:
            raise HTTPException(
                status_code=503,
                detail="Alert batch exceeds ingestion capacity.",
                headers={"Retry-After": "10"},
            )

        try:
            normalized = tuple(normalize_alertmanager_alert(alert) for alert in alerts)
        except (TypeError, ValueError) as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid alert payload.",
            ) from exc

        incidents = tuple(
            incident
            for incident in normalized
            if incident is not None and incident.alert_status.value == "firing"
        )

        try:
            inserted = await run_in_threadpool(
                inbox.enqueue,
                incidents,
            )
        except (AlertInboxFullError, sqlite3.Error) as exc:
            raise HTTPException(
                status_code=503,
                detail="Alert persistence unavailable.",
                headers={"Retry-After": "10"},
            ) from exc

        return {
            "accepted": len(incidents),
            "inserted": inserted,
        }

    return receive_alerts
