"""Regression tests for PostgreSQL diagnostic deadline handling."""

from unittest.mock import MagicMock

import pytest

from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.scoped_deadline_provider import (
    investigation_deadline_scope,
)
from services.ai_sre_agent.tools.postgres import (
    PostgresDiagnosticTool,
)


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_tool():
    connection = MagicMock()
    cursor = connection.__enter__.return_value.cursor.return_value
    cursor.__enter__.return_value.fetchone.return_value = {"value": 1}

    factory = MagicMock(return_value=connection)

    return PostgresDiagnosticTool(
        connection_factory=factory,
    ), factory


def test_no_deadline_preserves_existing_behavior():
    tool, factory = make_tool()

    assert tool._fetch_one("SELECT 1") == {"value": 1}
    factory.assert_called_once()


def test_expired_deadline_blocks_database_connection():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(1.0, clock=clock)
    clock.now += 1.0

    tool, factory = make_tool()

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        tool._fetch_one("SELECT 1")

    factory.assert_not_called()


def test_cancelled_deadline_blocks_database_connection():
    deadline = InvestigationDeadline.after(
        30.0,
        cancelled=lambda: True,
    )

    tool, factory = make_tool()

    with (
        pytest.raises(InvestigationCancelled),
        investigation_deadline_scope(deadline),
    ):
        tool._fetch_one("SELECT 1")

    factory.assert_not_called()


def test_expiration_during_fetch_one_rejects_result():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(2.0, clock=clock)

    tool, factory = make_tool()
    connection = factory.return_value
    cursor = connection.__enter__.return_value.cursor.return_value
    cursor = cursor.__enter__.return_value

    def expire_during_query(*args):
        clock.now += 3.0

    cursor.execute.side_effect = expire_during_query

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        tool._fetch_one("SELECT 1")

    factory.assert_called_once()
    cursor.execute.assert_called_once()


def test_expiration_during_fetch_all_rejects_result():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(2.0, clock=clock)

    tool, factory = make_tool()
    connection = factory.return_value
    cursor = connection.__enter__.return_value.cursor.return_value
    cursor = cursor.__enter__.return_value

    def expire_during_query(*args):
        clock.now += 3.0

    cursor.execute.side_effect = expire_during_query

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        tool._fetch_all("SELECT 1")

    factory.assert_called_once()
    cursor.execute.assert_called_once()


def test_cancellation_during_fetch_one_is_preserved():
    cancelled = [False]

    deadline = InvestigationDeadline.after(
        30.0,
        cancelled=lambda: cancelled[0],
    )

    tool, factory = make_tool()
    connection = factory.return_value
    cursor = connection.__enter__.return_value.cursor.return_value
    cursor = cursor.__enter__.return_value

    def cancel_during_query(*args):
        cancelled[0] = True

    cursor.execute.side_effect = cancel_during_query

    with (
        pytest.raises(InvestigationCancelled),
        investigation_deadline_scope(deadline),
    ):
        tool._fetch_one("SELECT 1")

    factory.assert_called_once()


def test_deadline_exception_from_database_is_preserved():
    tool, factory = make_tool()
    connection = factory.return_value
    cursor = connection.__enter__.return_value.cursor.return_value
    cursor = cursor.__enter__.return_value

    cursor.execute.side_effect = InvestigationDeadlineExceeded(
        "Synthetic deadline expiration."
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        tool._fetch_one("SELECT 1")

    factory.assert_called_once()
