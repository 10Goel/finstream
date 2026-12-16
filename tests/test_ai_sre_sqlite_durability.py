"""Tests for Linux SQLite backup directory synchronization."""

from __future__ import annotations

import os
import stat
from unittest.mock import patch

import pytest

from services.ai_sre_agent.sqlite_durability import (
    sync_parent_directory,
)


def test_syncs_parent_directory(tmp_path):
    backup = tmp_path / "backup.sqlite3"

    real_fsync = os.fsync
    observed = []

    def inspect_fsync(descriptor):
        mode = os.fstat(descriptor).st_mode

        assert stat.S_ISDIR(mode)

        observed.append(True)
        return real_fsync(descriptor)

    with patch(
        "services.ai_sre_agent.sqlite_durability.os.fsync",
        side_effect=inspect_fsync,
    ):
        sync_parent_directory(backup)

    assert observed == [True]


def test_directory_sync_failure_propagates(tmp_path):
    backup = tmp_path / "backup.sqlite3"

    with (
        patch(
            "services.ai_sre_agent.sqlite_durability.os.fsync",
            side_effect=OSError("simulated directory sync failure"),
        ),
        pytest.raises(
            OSError,
            match="simulated directory sync failure",
        ),
    ):
        sync_parent_directory(backup)


def test_missing_parent_directory_is_rejected(tmp_path):
    backup = tmp_path / "missing" / "backup.sqlite3"

    with pytest.raises(FileNotFoundError):
        sync_parent_directory(backup)
