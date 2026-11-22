"""Fail-closed SQLite backup safety regression tests."""

from __future__ import annotations

import sqlite3

import pytest

from services.ai_sre_agent.sqlite_backup import backup_database


def test_corrupt_source_leaves_no_backup_artifact(tmp_path):
    source = tmp_path / "corrupt.sqlite3"
    destination = tmp_path / "backup.sqlite3"

    original = b"not a valid sqlite database"
    source.write_bytes(original)

    with pytest.raises((sqlite3.DatabaseError, ValueError, RuntimeError, OSError)):
        backup_database(source, destination)

    assert source.read_bytes() == original
    assert not destination.exists()


def test_source_cannot_overwrite_itself(tmp_path):
    source = tmp_path / "source.sqlite3"

    connection = sqlite3.connect(source)
    try:
        connection.execute("CREATE TABLE records (value TEXT NOT NULL)")
        connection.execute(
            "INSERT INTO records VALUES (?)",
            ("preserve",),
        )
        connection.commit()
    finally:
        connection.close()

    original = source.read_bytes()

    with pytest.raises((FileExistsError, ValueError)):
        backup_database(source, source)

    assert source.read_bytes() == original

    with sqlite3.connect(source) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)

        assert connection.execute("SELECT value FROM records").fetchall() == [
            ("preserve",)
        ]
