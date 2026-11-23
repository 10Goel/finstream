"""Safety invariants for explicit archival execution."""

from datetime import datetime, timezone
from unittest.mock import Mock

import pytest

from services.ai_sre_agent.retention import AlertRetentionPolicy
from services.ai_sre_agent.retention_executor import (
    RetentionExecutionDenied,
    execute_retention,
)

NOW = datetime(2026, 11, 7, tzinfo=timezone.utc)


def test_default_dry_run_never_accesses_archive():
    inbox = Mock()

    result = execute_retention(
        inbox=inbox,
        policy=AlertRetentionPolicy(),
        now=NOW,
    )

    assert result.dry_run is True
    assert result.archived_count is None

    inbox.archive_terminal.assert_not_called()


def test_enabled_dry_run_still_never_archives():
    inbox = Mock()

    result = execute_retention(
        inbox=inbox,
        policy=AlertRetentionPolicy(enabled=True),
        now=NOW,
        dry_run=True,
        confirmed=True,
    )

    assert result.dry_run is True
    inbox.archive_terminal.assert_not_called()


def test_disabled_policy_cannot_mutate():
    inbox = Mock()

    with pytest.raises(RetentionExecutionDenied):
        execute_retention(
            inbox=inbox,
            policy=AlertRetentionPolicy(),
            now=NOW,
            dry_run=False,
            confirmed=True,
        )

    inbox.archive_terminal.assert_not_called()


def test_missing_confirmation_cannot_mutate():
    inbox = Mock()

    with pytest.raises(RetentionExecutionDenied):
        execute_retention(
            inbox=inbox,
            policy=AlertRetentionPolicy(enabled=True),
            now=NOW,
            dry_run=False,
            confirmed=False,
        )

    inbox.archive_terminal.assert_not_called()


def test_archive_failure_propagates():
    inbox = Mock()

    inbox.archive_terminal.side_effect = RuntimeError("Simulated storage failure.")

    with pytest.raises(
        RuntimeError,
        match="Simulated storage failure",
    ):
        execute_retention(
            inbox=inbox,
            policy=AlertRetentionPolicy(enabled=True),
            now=NOW,
            dry_run=False,
            confirmed=True,
        )

    inbox.archive_terminal.assert_called_once()


def test_batch_limit_and_cutoff_are_forwarded():
    inbox = Mock()
    inbox.archive_terminal.return_value = 3

    policy = AlertRetentionPolicy(
        enabled=True,
        terminal_retention_days=30,
        batch_limit=5,
    )

    result = execute_retention(
        inbox=inbox,
        policy=policy,
        now=NOW,
        dry_run=False,
        confirmed=True,
    )

    inbox.archive_terminal.assert_called_once_with(
        before=policy.cutoff(now=NOW),
        limit=5,
    )

    assert result.archived_count == 3
    assert result.dry_run is False


def test_invalid_time_never_archives():
    inbox = Mock()

    with pytest.raises(ValueError):
        execute_retention(
            inbox=inbox,
            policy=AlertRetentionPolicy(enabled=True),
            now=datetime(2026, 11, 7),  # noqa: DTZ001
            dry_run=False,
            confirmed=True,
        )

    inbox.archive_terminal.assert_not_called()
