"""Fail-closed production startup tests for durable inbox storage."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from services.ai_sre_agent import production


def configure(monkeypatch, tmp_path):
    settings = {
        "FINSTREAM_REPOSITORY_ROOT": str(Path.cwd()),
        "FINSTREAM_AI_SRE_MEMORY_DB": str(tmp_path / "history.sqlite3"),
        "FINSTREAM_AI_SRE_ALERT_INBOX_DB": str(tmp_path / "alert-inbox.sqlite3"),
        "FINSTREAM_KUBERNETES_NAMESPACE": "finstream",
        "FINSTREAM_KAFKA_BOOTSTRAP_SERVERS": "kafka:9092",
        "FINSTREAM_PROMETHEUS_URL": "http://prometheus:9090",
        "FINSTREAM_OLLAMA_URL": "http://ollama:11434",
        "AI_SRE_POSTGRES_USER": "readonly_test",
        "AI_SRE_POSTGRES_PASSWORD": "dummy_test_value",
    }

    for name, value in settings.items():
        monkeypatch.setenv(name, value)

    return settings


def test_missing_inbox_rejects_production_startup(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)

    monkeypatch.delenv("FINSTREAM_AI_SRE_ALERT_INBOX_DB")

    kube_config = Mock()

    monkeypatch.setattr(
        production.config,
        "load_incluster_config",
        kube_config,
    )

    with pytest.raises(ValueError):
        production.create_production_runtime()

    kube_config.assert_not_called()


def test_shared_memory_path_rejects_startup(monkeypatch, tmp_path):
    settings = configure(monkeypatch, tmp_path)

    monkeypatch.setenv(
        "FINSTREAM_AI_SRE_ALERT_INBOX_DB",
        settings["FINSTREAM_AI_SRE_MEMORY_DB"],
    )

    kube_config = Mock()

    monkeypatch.setattr(
        production.config,
        "load_incluster_config",
        kube_config,
    )

    with pytest.raises(ValueError, match="separate"):
        production.create_production_runtime()

    kube_config.assert_not_called()


def test_relative_inbox_path_rejects_startup(monkeypatch, tmp_path):
    configure(monkeypatch, tmp_path)

    monkeypatch.setenv(
        "FINSTREAM_AI_SRE_ALERT_INBOX_DB",
        "alert-inbox.sqlite3",
    )

    kube_config = Mock()

    monkeypatch.setattr(
        production.config,
        "load_incluster_config",
        kube_config,
    )

    with pytest.raises(ValueError, match="absolute"):
        production.create_production_runtime()

    kube_config.assert_not_called()
