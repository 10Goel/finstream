"""Regression tests for PostgreSQL deadline-aware connection settings."""

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.scoped_deadline_provider import (
    investigation_deadline_scope,
)
from services.ai_sre_agent.tools.postgres import PostgresDiagnosticTool


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


@pytest.fixture
def setup_connection(monkeypatch):
    monkeypatch.setenv("AI_SRE_POSTGRES_USER", "diagnostic_user")
    monkeypatch.setenv("AI_SRE_POSTGRES_PASSWORD", "test-only-password")

    connect = Mock()
    monkeypatch.setattr(
        "services.ai_sre_agent.tools.postgres.psycopg.connect",
        connect,
    )

    return connect


def test_no_deadline_preserves_configured_limits(setup_connection):
    tool = PostgresDiagnosticTool.from_environment()

    tool._connection_factory()

    kwargs = setup_connection.call_args.kwargs

    assert kwargs["connect_timeout"] == 5
    assert "statement_timeout=5000" in kwargs["options"]
    assert "lock_timeout=2000" in kwargs["options"]
    assert "default_transaction_read_only=on" in kwargs["options"]


def test_active_deadline_bounds_connection_settings(setup_connection):
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        1.25,
        clock=clock,
    )

    tool = PostgresDiagnosticTool.from_environment()

    with investigation_deadline_scope(deadline):
        tool._connection_factory()

    kwargs = setup_connection.call_args.kwargs

    assert kwargs["connect_timeout"] == 2
    assert "statement_timeout=1250" in kwargs["options"]
    assert "lock_timeout=1250" in kwargs["options"]
    assert "default_transaction_read_only=on" in kwargs["options"]


def test_long_deadline_preserves_original_ceiling(setup_connection):
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        120.0,
        clock=clock,
    )

    tool = PostgresDiagnosticTool.from_environment()

    with investigation_deadline_scope(deadline):
        tool._connection_factory()

    kwargs = setup_connection.call_args.kwargs

    assert kwargs["connect_timeout"] == 5
    assert "statement_timeout=5000" in kwargs["options"]
    assert "lock_timeout=2000" in kwargs["options"]


def test_expiration_prevents_connection(setup_connection):
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        1.0,
        clock=clock,
    )

    tool = PostgresDiagnosticTool.from_environment()

    with investigation_deadline_scope(deadline):
        clock.now += 2.0

        with pytest.raises(InvestigationDeadlineExceeded):
            tool._connection_factory()

    setup_connection.assert_not_called()
