"""Safety tests for explicitly controlled archival."""

from datetime import datetime, timezone

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.retention import AlertRetentionPolicy
from services.ai_sre_agent.retention_executor import (
    RetentionExecutionDenied,
    execute_retention,
)
from tests.test_ai_sre_alert_archival import make_completed

NOW = datetime(2025, 1, 31, tzinfo=timezone.utc)


def make_inbox(tmp_path):
    path = tmp_path / "executor.sqlite3"
    return SQLiteAlertInbox(path)


def test_default_dry_run_does_not_archive(tmp_path):
    inbox = make_inbox(tmp_path)
    make_completed(inbox, inbox.path, "first")

    result = execute_retention(
        inbox=inbox,
        policy=AlertRetentionPolicy(),
        now=NOW,
    )

    assert result.dry_run is True
    assert result.archived_count is None
    assert inbox.active_count() == 0
    assert inbox.pending_count() == 1


def test_enabled_policy_still_requires_confirmation(tmp_path):
    inbox = make_inbox(tmp_path)
    make_completed(inbox, inbox.path, "first")

    with pytest.raises(RetentionExecutionDenied):
        execute_retention(
            inbox=inbox,
            policy=AlertRetentionPolicy(enabled=True),
            now=NOW,
            dry_run=False,
        )

    assert inbox.pending_count() == 1


def test_disabled_policy_cannot_execute(tmp_path):
    inbox = make_inbox(tmp_path)
    make_completed(inbox, inbox.path, "first")

    with pytest.raises(RetentionExecutionDenied):
        execute_retention(
            inbox=inbox,
            policy=AlertRetentionPolicy(),
            now=NOW,
            dry_run=False,
            confirmed=True,
        )

    assert inbox.pending_count() == 1


def test_explicit_execution_archives_one_batch(tmp_path):
    inbox = make_inbox(tmp_path)
    make_completed(inbox, inbox.path, "first")
    make_completed(inbox, inbox.path, "second")

    policy = AlertRetentionPolicy(
        enabled=True,
        terminal_retention_days=30,
        batch_limit=1,
    )

    result = execute_retention(
        inbox=inbox,
        policy=policy,
        now=NOW,
        dry_run=False,
        confirmed=True,
    )

    assert result.dry_run is False
    assert result.archived_count == 1
    assert inbox.pending_count() == 1


@pytest.mark.parametrize(
    ("dry_run", "confirmed"),
    [
        (1, False),
        (True, 1),
        ("false", False),
    ],
)
def test_invalid_execution_flags(
    tmp_path,
    dry_run,
    confirmed,
):
    inbox = make_inbox(tmp_path)

    with pytest.raises(TypeError):
        execute_retention(
            inbox=inbox,
            policy=AlertRetentionPolicy(),
            now=NOW,
            dry_run=dry_run,
            confirmed=confirmed,
        )
