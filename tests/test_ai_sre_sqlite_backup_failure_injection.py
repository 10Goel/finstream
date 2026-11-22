"""Failure-injection contracts for atomic SQLite backup publication."""

from __future__ import annotations

import os
import sqlite3
from unittest.mock import patch

import pytest

from services.ai_sre_agent.sqlite_backup import (
    backup_database,
    verify_integrity,
)


def create_source(path):
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE incidents (message TEXT NOT NULL)")
        connection.execute(
            "INSERT INTO incidents VALUES (?)",
            ("original incident",),
        )


def temporary_files(directory, destination):
    return list(directory.glob(f".{destination.name}.*.tmp"))


def test_backup_not_visible_before_publication(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"

    create_source(source)

    real_link = os.link
    observed = []

    def inspect_publication(temporary, final):
        assert not destination.exists()
        assert final == destination

        verify_integrity(temporary)

        with sqlite3.connect(temporary) as connection:
            rows = connection.execute("SELECT message FROM incidents").fetchall()

        assert rows == [("original incident",)]

        observed.append(True)
        return real_link(temporary, final)

    with patch(
        "services.ai_sre_agent.sqlite_backup.os.link",
        side_effect=inspect_publication,
    ):
        backup_database(source, destination)

    assert observed == [True]
    verify_integrity(destination)
    assert temporary_files(tmp_path, destination) == []


def test_interruption_before_publication_cleans_up(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"

    create_source(source)

    with (
        patch(
            "services.ai_sre_agent.sqlite_backup.os.link",
            side_effect=KeyboardInterrupt,
        ),
        pytest.raises(KeyboardInterrupt),
    ):
        backup_database(source, destination)

    assert not destination.exists()
    assert temporary_files(tmp_path, destination) == []
    verify_integrity(source)


def test_sync_failure_does_not_publish_backup(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backup.sqlite3"

    create_source(source)

    with (
        patch(
            "services.ai_sre_agent.sqlite_backup.os.fsync",
            side_effect=OSError("simulated sync failure"),
        ),
        pytest.raises(OSError, match="simulated sync failure"),
    ):
        backup_database(source, destination)

    assert not destination.exists()
    assert temporary_files(tmp_path, destination) == []
    verify_integrity(source)
