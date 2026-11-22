"""Safety tests for atomic SQLite backup publication."""

from __future__ import annotations

import sqlite3
from unittest.mock import patch

import pytest

from services.ai_sre_agent.sqlite_backup import (
    backup_database,
    verify_integrity,
)


def make_database(path):
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE records (value TEXT NOT NULL)")
        connection.execute("INSERT INTO records VALUES ('preserved')")


def temporary_artifacts(directory, destination):
    return list(directory.glob(f".{destination.name}.*.tmp"))


def test_successful_backup_is_published_and_clean(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"

    make_database(source)

    backup_database(source, destination)

    verify_integrity(destination)

    with sqlite3.connect(destination) as connection:
        rows = connection.execute("SELECT value FROM records").fetchall()

    assert rows == [("preserved",)]
    assert temporary_artifacts(tmp_path, destination) == []


def test_failed_verification_cleans_temporary_backup(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"

    make_database(source)

    original_verify = verify_integrity

    def reject_temporary(path):
        if path == source:
            return original_verify(path)

        raise RuntimeError("Simulated backup validation failure.")

    with (
        patch(
            "services.ai_sre_agent.sqlite_backup.verify_integrity",
            side_effect=reject_temporary,
        ),
        pytest.raises(RuntimeError, match="Simulated backup"),
    ):
        backup_database(source, destination)

    assert not destination.exists()
    assert temporary_artifacts(tmp_path, destination) == []

    verify_integrity(source)


def test_publication_collision_preserves_existing_file(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"

    make_database(source)

    original_link = __import__("os").link
    sentinel = b"another process owns this destination"

    def competing_publication(src, dst):
        destination.write_bytes(sentinel)
        return original_link(src, dst)

    with (
        patch(
            "services.ai_sre_agent.sqlite_backup.os.link",
            side_effect=competing_publication,
        ),
        pytest.raises(FileExistsError),
    ):
        backup_database(source, destination)

    assert destination.read_bytes() == sentinel
    assert temporary_artifacts(tmp_path, destination) == []

    verify_integrity(source)
