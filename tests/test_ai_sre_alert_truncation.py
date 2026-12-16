"""Alertmanager webhook notification-integrity tests."""

import pytest
from fastapi.testclient import TestClient

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.runtime import create_app
from tests.test_ai_sre_alert_webhook_batch import (
    TOKEN,
    make_batch,
)


@pytest.fixture
def webhook(tmp_path):
    inbox = SQLiteAlertInbox(
        tmp_path / "truncation.sqlite3"
    )
    client = TestClient(
        create_app(
            alert_inbox=inbox,
            alert_webhook_token=TOKEN,
        )
    )
    with client:
        yield client, inbox


def post_alerts(client, *, truncated, include_field=True):
    payload = {
        "version": "4",
        "alerts": make_batch(1),
    }

    if include_field:
        payload["truncatedAlerts"] = truncated

    return client.post(
        "/internal/alerts",
        json=payload,
        headers={
            "Authorization": f"Bearer {TOKEN}",
        },
    )


def test_zero_truncation_accepted(webhook):
    client, inbox = webhook

    response = post_alerts(client, truncated=0)

    assert response.status_code == 200
    assert response.json()["inserted"] == 1
    assert inbox.pending_count() == 1


def test_missing_field_remains_compatible(webhook):
    client, inbox = webhook

    response = post_alerts(
        client,
        truncated=None,
        include_field=False,
    )

    assert response.status_code == 200
    assert inbox.pending_count() == 1


@pytest.mark.parametrize("count", [1, 5, 100])
def test_truncated_notification_rejected(webhook, count):
    client, inbox = webhook

    response = post_alerts(
        client,
        truncated=count,
    )

    assert response.status_code == 503
    assert response.headers["retry-after"] == "10"
    assert inbox.pending_count() == 0


@pytest.mark.parametrize(
    "value",
    [-1, True, None, "1", 1.5],
)
def test_invalid_truncation_rejected(webhook, value):
    client, inbox = webhook

    response = post_alerts(
        client,
        truncated=value,
    )

    assert response.status_code == 400
    assert inbox.pending_count() == 0


def test_unauthorized_truncated_notification(webhook):
    client, inbox = webhook

    response = client.post(
        "/internal/alerts",
        json={
            "version": "4",
            "truncatedAlerts": 1,
            "alerts": make_batch(1),
        },
    )

    assert response.status_code == 401
    assert inbox.pending_count() == 0
