"""Regression tests for bounded AI-SRE webhook batches."""

from fastapi.testclient import TestClient

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.runtime import create_app
from tests.test_ai_sre_alert_admission import make_alert

TOKEN = "finstream-batch-test-" + "x" * 48
URL = "/internal/alerts"


def make_batch(count):
    alerts = []

    for index in range(count):
        alert = make_alert()
        alert["fingerprint"] = f"batch-{index:04d}"
        alerts.append(alert)

    return alerts


def send(client, alerts):
    return client.post(
        URL,
        json={"version": "4", "alerts": alerts},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )


def test_33_alerts_are_accepted(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "batch33.sqlite3")
    client = TestClient(
        create_app(
            alert_inbox=inbox,
            alert_webhook_token=TOKEN,
        )
    )

    response = send(client, make_batch(33))

    assert response.status_code == 200
    assert response.json()["inserted"] == 33
    assert inbox.pending_count() == 33


def test_128_alerts_are_accepted_and_deduplicated(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "batch128.sqlite3")
    client = TestClient(
        create_app(
            alert_inbox=inbox,
            alert_webhook_token=TOKEN,
        )
    )

    alerts = make_batch(128)

    first = send(client, alerts)
    assert first.status_code == 200
    assert first.json()["inserted"] == 128

    second = send(client, alerts)
    assert second.status_code == 200
    assert second.json()["inserted"] == 0

    assert inbox.pending_count() == 128


def test_capacity_rejection_is_atomic(tmp_path):
    inbox = SQLiteAlertInbox(
        tmp_path / "capacity.sqlite3",
        max_pending=32,
    )
    client = TestClient(
        create_app(
            alert_inbox=inbox,
            alert_webhook_token=TOKEN,
        )
    )

    response = send(client, make_batch(33))

    assert response.status_code == 503
    assert response.headers["retry-after"] == "10"
    assert inbox.pending_count() == 0


def test_129_alerts_are_rejected_before_persistence(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "batch129.sqlite3")
    client = TestClient(
        create_app(
            alert_inbox=inbox,
            alert_webhook_token=TOKEN,
        )
    )

    response = send(client, make_batch(129))

    assert response.status_code == 503
    assert inbox.pending_count() == 0
