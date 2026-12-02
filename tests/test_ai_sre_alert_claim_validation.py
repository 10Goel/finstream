"""Regression tests for durable alert claim lease validation."""

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox


@pytest.mark.parametrize(
    "invalid",
    [
        True,
        False,
        None,
        "300",
        0,
        -1,
        3600.1,
        float("nan"),
        float("inf"),
        float("-inf"),
    ],
)
def test_claim_rejects_invalid_lease_before_connection(
    monkeypatch,
    invalid,
):
    def forbidden_connect(self):
        raise AssertionError("Invalid lease attempted a database connection.")

    monkeypatch.setattr(
        SQLiteAlertInbox,
        "_connect",
        forbidden_connect,
    )

    inbox = object.__new__(SQLiteAlertInbox)

    with pytest.raises(ValueError, match="Invalid lease duration"):
        inbox.claim_next(lease_seconds=invalid)


@pytest.mark.parametrize(
    "valid",
    [0.1, 1, 300.0, 3600],
)
def test_valid_lease_reaches_connection_boundary(
    monkeypatch,
    valid,
):
    class ConnectionReached(Exception):
        pass

    def blocked_connect(self):
        raise ConnectionReached

    monkeypatch.setattr(
        SQLiteAlertInbox,
        "_connect",
        blocked_connect,
    )

    inbox = object.__new__(SQLiteAlertInbox)

    with pytest.raises(ConnectionReached):
        inbox.claim_next(lease_seconds=valid)
