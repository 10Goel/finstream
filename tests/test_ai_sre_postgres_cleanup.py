"""PostgreSQL deadline and resource cleanup regression tests."""

from unittest.mock import MagicMock, Mock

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
    PostgresDiagnosticError,
    PostgresDiagnosticTool,
)


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_tool():
    connection = MagicMock()
    connection.__enter__.return_value = connection

    cursor = MagicMock()
    cursor.__enter__.return_value = cursor

    connection.cursor.return_value = cursor

    factory = Mock(return_value=connection)

    tool = PostgresDiagnosticTool(factory)

    return tool, factory, connection, cursor


def assert_resources_closed(connection, cursor):
    cursor.__exit__.assert_called_once()
    connection.__exit__.assert_called_once()


def test_query_failure_closes_resources():
    tool, factory, connection, cursor = make_tool()

    cursor.execute.side_effect = RuntimeError("query failed")

    with pytest.raises(PostgresDiagnosticError):
        tool._fetch_one("SELECT 1")

    factory.assert_called_once()
    assert_resources_closed(connection, cursor)


def test_fetch_all_failure_closes_resources():
    tool, factory, connection, cursor = make_tool()

    cursor.fetchall.side_effect = RuntimeError("fetch failed")

    with pytest.raises(PostgresDiagnosticError):
        tool._fetch_all("SELECT 1")

    factory.assert_called_once()
    assert_resources_closed(connection, cursor)


def test_deadline_expiration_closes_resources():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        1.0,
        clock=clock,
    )

    tool, factory, connection, cursor = make_tool()

    def slow_execute(*args):
        del args
        clock.now += 2.0

    cursor.execute.side_effect = slow_execute
    cursor.fetchone.return_value = {"value": 1}

    with (
        investigation_deadline_scope(deadline),
        pytest.raises(InvestigationDeadlineExceeded),
    ):
        tool._fetch_one("SELECT 1")

    factory.assert_called_once()
    assert_resources_closed(connection, cursor)


def test_cancellation_closes_resources():
    cancelled = [False]

    deadline = InvestigationDeadline.after(
        30.0,
        cancelled=lambda: cancelled[0],
    )

    tool, factory, connection, cursor = make_tool()

    def cancel_during_query(*args):
        del args
        cancelled[0] = True

    cursor.execute.side_effect = cancel_during_query
    cursor.fetchone.return_value = {"value": 1}

    with (
        investigation_deadline_scope(deadline),
        pytest.raises(InvestigationCancelled),
    ):
        tool._fetch_one("SELECT 1")

    factory.assert_called_once()
    assert_resources_closed(connection, cursor)


def test_expired_deadline_prevents_connection():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        1.0,
        clock=clock,
    )

    clock.now += 2.0

    tool, factory, _, _ = make_tool()

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        tool._fetch_one("SELECT 1")

    factory.assert_not_called()
