"""Tests for guarded alert-inbox runtime injection."""

from __future__ import annotations

from fastapi.testclient import TestClient

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.runtime import create_app


def test_runtime_accepts_dedicated_alert_inbox(tmp_path):
    path = tmp_path / "alerts.sqlite3"
    inbox = SQLiteAlertInbox(path)

    app = create_app(alert_inbox=inbox)

    assert app.state.alert_inbox is inbox
    assert inbox.path == path

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/metrics").status_code == 200


def test_inbox_injection_does_not_expose_alert_routes(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "alerts.sqlite3")

    app = create_app(alert_inbox=inbox)

    with TestClient(app) as client:
        assert client.post("/investigate", json={}).status_code == 404

        assert client.post("/remediate", json={}).status_code == 404

        assert client.post("/alerts", json={}).status_code == 404


def test_runtime_without_inbox_remains_compatible():
    app = create_app()

    assert app.state.alert_inbox is None

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
