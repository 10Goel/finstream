"""Safety and delivery tests for AI-SRE alert ingestion."""

from __future__ import annotations

import json
import sqlite3
from unittest.mock import Mock

from fastapi.testclient import TestClient

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.runtime import create_app
from tests.test_ai_sre_alert_admission import make_alert

TOKEN = "finstream-test-token-" + "x" * 48
URL = "/internal/alerts"


def make_client(tmp_path):
    inbox = SQLiteAlertInbox(
        tmp_path / "webhook-inbox.sqlite3",
        max_pending=2,
    )
    app = create_app(
        alert_inbox=inbox,
        alert_webhook_token=TOKEN,
    )
    return TestClient(app), inbox


def headers(token=TOKEN):
    return {"Authorization": f"Bearer {token}"}


def payload(alerts):
    return {"version": "4", "alerts": alerts}


def test_webhook_requires_authentication(tmp_path):
    client, inbox = make_client(tmp_path)

    response = client.post(URL, json=payload([]))
    assert response.status_code == 401

    response = client.post(
        URL,
        json=payload([]),
        headers=headers("wrong"),
    )
    assert response.status_code == 401
    assert inbox.pending_count() == 0


def test_webhook_accepts_empty_batch(tmp_path):
    client, inbox = make_client(tmp_path)

    response = client.post(
        URL,
        json=payload([]),
        headers=headers(),
    )

    assert response.status_code == 200
    assert response.json() == {
        "accepted": 0,
        "inserted": 0,
    }
    assert inbox.pending_count() == 0


def test_webhook_rejects_bad_json(tmp_path):
    client, inbox = make_client(tmp_path)

    response = client.post(
        URL,
        content="{invalid",
        headers={
            **headers(),
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 400
    assert inbox.pending_count() == 0


def test_webhook_rejects_large_body(tmp_path):
    client, inbox = make_client(tmp_path)

    response = client.post(
        URL,
        content=json.dumps(
            {
                "version": "4",
                "alerts": [],
                "padding": "x" * (1024 * 1024 + 1),
            }
        ),
        headers={
            **headers(),
            "Content-Type": "application/json",
        },
    )

    assert response.status_code == 413
    assert inbox.pending_count() == 0


def test_webhook_rejects_oversized_batch(tmp_path):
    client, inbox = make_client(tmp_path)

    response = client.post(
        URL,
        json=payload([{}] * 129),
        headers=headers(),
    )

    assert response.status_code == 503
    assert response.headers["retry-after"] == "10"
    assert inbox.pending_count() == 0


def test_webhook_rejects_invalid_alert_atomically(tmp_path):
    client, inbox = make_client(tmp_path)

    response = client.post(
        URL,
        json=payload([make_alert(), {}]),
        headers=headers(),
    )

    assert response.status_code == 400
    assert inbox.pending_count() == 0


def test_webhook_deduplicates_after_restart(tmp_path):
    path = tmp_path / "durable.sqlite3"
    alert = make_alert()

    first = SQLiteAlertInbox(path)
    client = TestClient(
        create_app(
            alert_inbox=first,
            alert_webhook_token=TOKEN,
        )
    )

    response = client.post(
        URL,
        json=payload([alert]),
        headers=headers(),
    )
    assert response.status_code == 200
    assert response.json()["inserted"] == 1

    reopened = SQLiteAlertInbox(path)
    second = TestClient(
        create_app(
            alert_inbox=reopened,
            alert_webhook_token=TOKEN,
        )
    )

    response = second.post(
        URL,
        json=payload([alert]),
        headers=headers(),
    )
    assert response.status_code == 200
    assert response.json()["inserted"] == 0
    assert reopened.pending_count() == 1


def test_webhook_returns_retryable_error_on_capacity(tmp_path):
    client, inbox = make_client(tmp_path)

    first = make_alert()
    assert inbox.enqueue((normalize_for_test(first),)) == 1

    second = dict(first)
    second["fingerprint"] = "another-fingerprint"

    third = dict(first)
    third["fingerprint"] = "third-fingerprint"

    assert (
        client.post(
            URL,
            json=payload([second]),
            headers=headers(),
        ).status_code
        == 200
    )

    response = client.post(
        URL,
        json=payload([third]),
        headers=headers(),
    )

    assert response.status_code == 503
    assert response.headers["retry-after"] == "10"
    assert inbox.pending_count() == 2


def normalize_for_test(alert):
    from services.ai_sre_agent.alert_normalization import (
        normalize_alertmanager_alert,
    )

    incident = normalize_alertmanager_alert(alert)
    assert incident is not None
    return incident


def test_webhook_returns_retryable_database_error(tmp_path):
    client, inbox = make_client(tmp_path)

    inbox.enqueue = Mock(side_effect=sqlite3.OperationalError("database locked"))

    response = client.post(
        URL,
        json=payload([make_alert()]),
        headers=headers(),
    )

    assert response.status_code == 503


def test_webhook_rejects_missing_inbox():
    try:
        create_app(alert_webhook_token=TOKEN)
    except ValueError:
        pass
    else:
        raise AssertionError("Missing inbox must fail closed.")


def test_webhook_is_disabled_by_default(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "disabled.sqlite3")
    client = TestClient(create_app(alert_inbox=inbox))

    assert client.post(URL, json={}).status_code == 404
    assert client.post("/investigate", json={}).status_code == 404
    assert client.post("/remediate", json={}).status_code == 404
