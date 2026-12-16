"""Populated SQLite alert inbox backup and recovery tests."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from tests.test_ai_sre_alert_archival import make_completed

TABLES = (
    "alert_inbox",
    "alert_delivery",
    "alert_identity",
    "alert_archive",
)


def snapshot(path):
    """Read table contents without modifying the database."""
    with sqlite3.connect(path) as connection:
        return {
            table: sorted(
                connection.execute(f"SELECT * FROM {table}").fetchall(),
                key=repr,
            )
            for table in TABLES
        }


def test_populated_backup_preserves_alert_records(tmp_path):
    source_path = tmp_path / "source.sqlite3"
    backup_path = tmp_path / "backup.sqlite3"

    inbox = SQLiteAlertInbox(source_path)

    make_completed(inbox, source_path, "first")
    make_completed(inbox, source_path, "second")

    archived = inbox.archive_terminal(
        before=datetime(2100, 1, 1, tzinfo=timezone.utc),
        limit=1,
    )

    assert archived == 1

    original = snapshot(source_path)

    assert len(original["alert_identity"]) == 2
    assert len(original["alert_archive"]) == 1
    assert len(original["alert_inbox"]) == 1

    with (
        sqlite3.connect(source_path) as source,
        sqlite3.connect(backup_path) as backup,
    ):
        source.backup(backup)

    with sqlite3.connect(backup_path) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    assert snapshot(backup_path) == original

    restored = SQLiteAlertInbox(backup_path)

    assert restored.active_count() == 0

    assert snapshot(backup_path) == original


def test_backup_remains_independent(tmp_path):
    source_path = tmp_path / "source.sqlite3"
    backup_path = tmp_path / "backup.sqlite3"

    inbox = SQLiteAlertInbox(source_path)

    make_completed(inbox, source_path, "first")

    with (
        sqlite3.connect(source_path) as source,
        sqlite3.connect(backup_path) as backup,
    ):
        source.backup(backup)

    saved = snapshot(backup_path)

    make_completed(inbox, source_path, "second")

    assert snapshot(source_path) != saved
    assert snapshot(backup_path) == saved

    restored = SQLiteAlertInbox(backup_path)

    assert restored.pending_count() == 1
