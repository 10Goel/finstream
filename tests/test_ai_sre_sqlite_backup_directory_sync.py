"""Directory durability contracts for SQLite backup publication."""

from __future__ import annotations

import sqlite3
from unittest.mock import patch

import pytest

from services.ai_sre_agent.sqlite_backup import backup_database
from services.ai_sre_agent.sqlite_durability import (
    sync_parent_directory,
)


def make_database(path):
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE incidents (message TEXT NOT NULL)")
        connection.execute(
            "INSERT INTO incidents VALUES (?)",
            ("original incident",),
        )


def read_messages(path):
    with sqlite3.connect(path) as connection:
        return connection.execute("SELECT message FROM incidents").fetchall()


def temporary_artifacts(directory, destination):
    return list(directory.glob(f".{destination.name}.*.tmp"))


def test_successful_backup_syncs_parent_directory(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"

    make_database(source)

    with patch(
        "services.ai_sre_agent.sqlite_backup.sync_parent_directory",
        wraps=sync_parent_directory,
    ) as directory_sync:
        backup_database(source, destination)

    assert directory_sync.call_count == 2
    assert all(
        entry.args == (destination,) and entry.kwargs == {}
        for entry in directory_sync.call_args_list
    )

    assert read_messages(destination) == [("original incident",)]
    assert temporary_artifacts(tmp_path, destination) == []


def test_directory_sync_failure_preserves_published_backup(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"

    make_database(source)

    with (
        patch(
            "services.ai_sre_agent.sqlite_backup.sync_parent_directory",
            side_effect=OSError("simulated directory sync failure"),
        ),
        pytest.raises(
            OSError,
            match="simulated directory sync failure",
        ),
    ):
        backup_database(source, destination)

    # Publication already happened before the simulated failure.
    # Do not delete a potentially valid published backup.
    assert destination.exists()

    assert read_messages(destination) == [("original incident",)]

    # Temporary pathname is removed by the existing finally block.
    assert temporary_artifacts(tmp_path, destination) == []

    # A subsequent invocation must not overwrite the backup.
    with pytest.raises(FileExistsError):
        backup_database(source, destination)

    assert read_messages(destination) == [("original incident",)]


def test_cleanup_sync_failure_preserves_published_backup(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"

    make_database(source)

    sync_calls = 0

    def fail_second_sync(path):
        nonlocal sync_calls
        assert path == destination
        sync_calls += 1

        if sync_calls == 2:
            raise OSError("simulated cleanup directory sync failure")

    with (
        patch(
            "services.ai_sre_agent.sqlite_backup.sync_parent_directory",
            side_effect=fail_second_sync,
        ),
        pytest.raises(
            OSError,
            match="simulated cleanup directory sync failure",
        ),
    ):
        backup_database(source, destination)

    assert sync_calls == 2
    assert destination.exists()

    assert read_messages(destination) == [("original incident",)]

    assert temporary_artifacts(tmp_path, destination) == []

    # Publication must remain exclusive even after a sync failure.
    with pytest.raises(FileExistsError):
        backup_database(source, destination)

    assert read_messages(destination) == [("original incident",)]
