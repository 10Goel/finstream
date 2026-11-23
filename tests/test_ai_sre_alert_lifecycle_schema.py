"""Regression tests for additive alert lifecycle metadata."""

import sqlite3

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_inbox import incident


def test_new_alert_gets_pending_lifecycle(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)

    assert inbox.enqueue((incident(),)) == 1

    with sqlite3.connect(path) as db:
        result = db.execute(
            "SELECT state, attempts FROM alert_delivery"
        ).fetchone()

    assert result == ("pending", 0)


def test_reopening_backfills_missing_lifecycle(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    assert inbox.enqueue((incident(),)) == 1

    with sqlite3.connect(path) as db:
        db.execute("DELETE FROM alert_delivery")

    reopened = SQLiteAlertInbox(path)

    assert reopened.pending_count() == 1

    with sqlite3.connect(path) as db:
        result = db.execute(
            "SELECT state FROM alert_delivery"
        ).fetchone()

    assert result == ("pending",)


def test_lifecycle_rejects_invalid_state(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path)
    assert inbox.enqueue((incident(),)) == 1

    with pytest.raises(sqlite3.IntegrityError), sqlite3.connect(path) as db:
        db.execute(
            "UPDATE alert_delivery SET state = ?",
            ("unknown",),
        )
