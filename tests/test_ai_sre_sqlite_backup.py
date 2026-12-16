"""Tests for SQLite-consistent backup and isolated recovery."""

from __future__ import annotations

import sqlite3

import pytest

from services.ai_sre_agent.sqlite_backup import (
    backup_database,
    restore_database,
    verify_integrity,
)


def create_database(path):
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE incidents (id INTEGER PRIMARY KEY, message TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO incidents (message) VALUES (?)",
            ("original incident",),
        )


def read_messages(path):
    with sqlite3.connect(path) as connection:
        return connection.execute(
            "SELECT message FROM incidents ORDER BY id"
        ).fetchall()


def test_backup_preserves_committed_data(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"

    create_database(source)
    backup_database(source, backup)

    verify_integrity(backup)

    assert read_messages(backup) == [
        ("original incident",),
    ]


def test_restore_into_new_database(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    restored = tmp_path / "restored.sqlite3"

    create_database(source)
    backup_database(source, backup)

    restore_database(backup, restored)

    assert read_messages(restored) == read_messages(source)


def test_existing_destination_is_not_overwritten(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "existing.sqlite3"

    create_database(source)
    destination.write_bytes(b"existing content")

    with pytest.raises(FileExistsError):
        backup_database(source, destination)

    assert destination.read_bytes() == b"existing content"


def test_missing_source_is_rejected(tmp_path):
    with pytest.raises(ValueError):
        backup_database(
            tmp_path / "missing.sqlite3",
            tmp_path / "backup.sqlite3",
        )


def test_corrupt_database_is_rejected(tmp_path):
    corrupted = tmp_path / "corrupted.sqlite3"
    corrupted.write_bytes(b"not a valid sqlite database")

    with pytest.raises((sqlite3.DatabaseError, RuntimeError)):
        verify_integrity(corrupted)


def test_backup_in_wal_mode(tmp_path):
    source = tmp_path / "wal-source.sqlite3"
    backup = tmp_path / "wal-backup.sqlite3"

    create_database(source)

    with sqlite3.connect(source) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            "INSERT INTO incidents (message) VALUES (?)",
            ("wal incident",),
        )

        connection.commit()

        backup_database(source, backup)

    assert read_messages(backup) == [
        ("original incident",),
        ("wal incident",),
    ]


def test_existing_restore_target_is_preserved(tmp_path):
    source = tmp_path / "source.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    target = tmp_path / "target.sqlite3"

    create_database(source)
    backup_database(source, backup)
    target.write_bytes(b"do not overwrite")

    with pytest.raises(FileExistsError):
        restore_database(backup, target)

    assert target.read_bytes() == b"do not overwrite"


def test_backup_excludes_uncommitted_wal_transaction(tmp_path):
    source = tmp_path / "uncommitted-source.sqlite3"
    backup = tmp_path / "uncommitted-backup.sqlite3"

    create_database(source)

    connection = sqlite3.connect(source)

    try:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            "INSERT INTO incidents (message) VALUES (?)",
            ("uncommitted incident",),
        )

        # The transaction must remain uncommitted.
        backup_database(source, backup)

        assert read_messages(backup) == [
            ("original incident",),
        ]

    finally:
        connection.rollback()
        connection.close()


def test_backup_restores_into_independent_database(tmp_path):
    source = tmp_path / "restore-source.sqlite3"
    backup = tmp_path / "restore-backup.sqlite3"
    restored = tmp_path / "restored.sqlite3"

    create_database(source)
    backup_database(source, backup)

    backup_connection = sqlite3.connect(backup)
    restored_connection = sqlite3.connect(restored)

    try:
        assert backup_connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)

        backup_connection.backup(restored_connection)

        assert restored_connection.execute("PRAGMA integrity_check").fetchone() == (
            "ok",
        )

    finally:
        restored_connection.close()
        backup_connection.close()

    assert read_messages(restored) == [
        ("original incident",),
    ]

    # Reopen from disk to verify the restored database.
    reopened = sqlite3.connect(restored)

    try:
        assert reopened.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    finally:
        reopened.close()
