"""Tests for dedicated alert inbox database configuration."""

from __future__ import annotations

import pytest

from services.ai_sre_agent.alert_storage import (
    resolve_alert_inbox_path,
)


def settings(tmp_path):
    return {
        "FINSTREAM_AI_SRE_MEMORY_DB": str(tmp_path / "history.sqlite3"),
        "FINSTREAM_AI_SRE_ALERT_INBOX_DB": str(tmp_path / "alert-inbox.sqlite3"),
    }


def test_valid_dedicated_database_path(tmp_path):
    path = resolve_alert_inbox_path(environ=settings(tmp_path))

    assert path == tmp_path / "alert-inbox.sqlite3"
    assert not path.exists()


def test_missing_inbox_configuration_rejected(tmp_path):
    values = settings(tmp_path)
    del values["FINSTREAM_AI_SRE_ALERT_INBOX_DB"]

    with pytest.raises(ValueError):
        resolve_alert_inbox_path(environ=values)


def test_shared_database_path_rejected(tmp_path):
    values = settings(tmp_path)
    values["FINSTREAM_AI_SRE_ALERT_INBOX_DB"] = values["FINSTREAM_AI_SRE_MEMORY_DB"]

    with pytest.raises(ValueError):
        resolve_alert_inbox_path(environ=values)


def test_relative_database_path_rejected(tmp_path):
    values = settings(tmp_path)
    values["FINSTREAM_AI_SRE_ALERT_INBOX_DB"] = "alert-inbox.sqlite3"

    with pytest.raises(ValueError):
        resolve_alert_inbox_path(environ=values)


def test_missing_parent_directory_rejected(tmp_path):
    values = settings(tmp_path)
    values["FINSTREAM_AI_SRE_ALERT_INBOX_DB"] = str(
        tmp_path / "missing" / "alert-inbox.sqlite3"
    )

    with pytest.raises(ValueError):
        resolve_alert_inbox_path(environ=values)


def test_directory_cannot_be_database_file(tmp_path):
    values = settings(tmp_path)
    values["FINSTREAM_AI_SRE_ALERT_INBOX_DB"] = str(tmp_path)

    with pytest.raises(ValueError):
        resolve_alert_inbox_path(environ=values)
