"""Tests for production alert-inbox dependency construction."""

from __future__ import annotations

import sqlite3

import pytest

from services.ai_sre_agent.production import (
    create_production_alert_inbox,
)


def configure(monkeypatch, tmp_path):
    memory = tmp_path / "history.sqlite3"
    inbox = tmp_path / "alert-inbox.sqlite3"

    monkeypatch.setenv(
        "FINSTREAM_AI_SRE_MEMORY_DB",
        str(memory),
    )
    monkeypatch.setenv(
        "FINSTREAM_AI_SRE_ALERT_INBOX_DB",
        str(inbox),
    )

    return memory, inbox


def test_factory_creates_dedicated_database(monkeypatch, tmp_path):
    memory, inbox_path = configure(monkeypatch, tmp_path)

    inbox = create_production_alert_inbox()

    assert inbox.path == inbox_path
    assert inbox_path.is_file()
    assert not memory.exists()

    with sqlite3.connect(inbox_path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    assert {
        "alert_inbox",
        "alert_delivery",
        "alert_identity",
        "alert_archive",
    } <= tables


def test_factory_reopens_existing_database(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)

    first = create_production_alert_inbox()
    second = create_production_alert_inbox()

    assert first.path == second.path
    assert second.pending_count() == 0


def test_factory_does_not_modify_memory_database(monkeypatch, tmp_path):
    memory, _ = configure(monkeypatch, tmp_path)

    memory.write_bytes(b"historical-memory-sentinel")

    create_production_alert_inbox()

    assert memory.read_bytes() == (b"historical-memory-sentinel")


def test_missing_configuration_fails_closed(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)

    monkeypatch.delenv("FINSTREAM_AI_SRE_ALERT_INBOX_DB")

    with pytest.raises(ValueError):
        create_production_alert_inbox()
