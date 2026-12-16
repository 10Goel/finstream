"""Controlled Alertmanager-to-SQLite integration tests."""

import sqlite3
from unittest.mock import Mock

from fastapi.testclient import TestClient

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.runtime import create_app
from tests.test_ai_sre_alert_webhook_batch import (
    TOKEN,
    make_batch,
)

URL = "/internal/alerts"


def make_notification():
    alerts = make_batch(2)

    return {
        "version": "4",
        "receiver": "finstream-ai-sre",
        "status": "firing",
        "alerts": alerts,
        "groupLabels": {
            "alertname": alerts[0]["labels"]["alertname"],
        },
        "commonLabels": {},
        "commonAnnotations": {},
        "externalURL": "http://alertmanager:9093",
        "groupKey": "finstream-integration-test",
        "truncatedAlerts": 0,
    }


def test_webhook_persists_and_deduplicates(tmp_path):
    path = tmp_path / "integration.sqlite3"
    inbox = SQLiteAlertInbox(path)

    investigation = Mock()

    app = create_app(
        alert_inbox=inbox,
        alert_webhook_token=TOKEN,
        investigation_service=investigation,
    )

    headers = {
        "Authorization": f"Bearer {TOKEN}",
    }

    notification = make_notification()

    with TestClient(app) as client:
        first = client.post(
            URL,
            json=notification,
            headers=headers,
        )

        assert first.status_code == 200
        assert first.json()["inserted"] == 2

        second = client.post(
            URL,
            json=notification,
            headers=headers,
        )

        assert second.status_code == 200
        assert second.json()["inserted"] == 0

        assert inbox.pending_count() == 2

        unauthorized = client.post(
            URL,
            json=notification,
        )

        assert unauthorized.status_code == 401
        assert inbox.pending_count() == 2

        assert client.post(
            "/remediate", json={}
        ).status_code == 404

        assert client.post(
            "/investigate", json={}
        ).status_code == 404

    investigation.assert_not_called()

    # Verify persistence directly after the HTTP client closes.
    with sqlite3.connect(path) as db:
        for table in (
            "alert_inbox",
            "alert_delivery",
            "alert_identity",
        ):
            count = db.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            assert count == 2, table

        integrity = db.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        assert integrity == "ok"

    # Opening the existing inbox must preserve records.
    reopened = SQLiteAlertInbox(path)
    assert reopened.pending_count() == 2

    # Incomplete notifications must not insert new records.
    notification["truncatedAlerts"] = 1
    notification["alerts"] = make_batch(3)

    with TestClient(app) as client:
        rejected = client.post(
            URL,
            json=notification,
            headers=headers,
        )

    assert rejected.status_code == 503
    assert reopened.pending_count() == 2
    investigation.assert_not_called()
