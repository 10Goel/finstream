"""Safety checks for AI-SRE production configuration."""

import pytest

from services.ai_sre_agent.production import (
    _required_setting,
    create_production_runtime,
)


def test_required_setting_rejects_missing(monkeypatch):
    monkeypatch.delenv("FINSTREAM_TEST_SETTING", raising=False)

    with pytest.raises(ValueError, match="configuration missing"):
        _required_setting("FINSTREAM_TEST_SETTING")


def test_required_setting_rejects_whitespace(monkeypatch):
    monkeypatch.setenv("FINSTREAM_TEST_SETTING", "   ")

    with pytest.raises(ValueError):
        _required_setting("FINSTREAM_TEST_SETTING")


def test_required_setting_accepts_value(monkeypatch):
    monkeypatch.setenv("FINSTREAM_TEST_SETTING", " value ")

    assert _required_setting("FINSTREAM_TEST_SETTING") == "value"


def test_production_requires_repository_root(monkeypatch):
    monkeypatch.delenv(
        "FINSTREAM_REPOSITORY_ROOT",
        raising=False,
    )

    with pytest.raises(
        ValueError,
        match="FINSTREAM_REPOSITORY_ROOT",
    ):
        create_production_runtime()


def test_production_composes_real_agent_without_network(
    monkeypatch,
    tmp_path,
):
    """Build real orchestration with mocked external clients."""
    from pathlib import Path
    from unittest.mock import Mock

    from fastapi.testclient import TestClient

    from services.ai_sre_agent import production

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

    load_config = Mock()
    core_api = Mock()
    apps_api = Mock()

    monkeypatch.setattr(
        production.config,
        "load_incluster_config",
        load_config,
    )
    monkeypatch.setattr(
        production.client,
        "CoreV1Api",
        Mock(return_value=core_api),
    )
    monkeypatch.setattr(
        production.client,
        "AppsV1Api",
        Mock(return_value=apps_api),
    )

    # Avoid Kafka client initialization/network behavior.
    kafka_constructor = Mock(return_value=Mock())

    monkeypatch.setattr(
        production,
        "KafkaDiagnosticTool",
        kafka_constructor,
    )

    runtime = production.create_production_runtime()

    assert runtime.app.state.alert_inbox is runtime.alert_inbox
    assert runtime.alert_inbox is not None
    assert runtime.alert_inbox.path == (tmp_path / "alert-inbox.sqlite3")
    assert runtime.alert_inbox.path.is_file()

    assert runtime.app.state.metrics is runtime.metrics
    assert runtime.app.state.investigation_service is runtime.investigation_service

    load_config.assert_called_once_with()
    kafka_constructor.assert_called_once()

    client = TestClient(runtime.app)

    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 200

    # No public investigation/remediation interface.
    assert client.post("/investigate").status_code == 404
    assert client.post("/remediate").status_code == 404


def test_production_rejects_missing_incluster_credentials(
    monkeypatch,
    tmp_path,
):
    """A production pod must not fall back to local kubeconfig."""
    from pathlib import Path
    from unittest.mock import Mock

    from kubernetes.config.config_exception import ConfigException

    from services.ai_sre_agent import production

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

    load_config = Mock(
        side_effect=ConfigException("In-cluster service account unavailable")
    )
    local_config = Mock()

    monkeypatch.setattr(
        production.config,
        "load_incluster_config",
        load_config,
    )
    monkeypatch.setattr(
        production.config,
        "load_kube_config",
        local_config,
    )

    with pytest.raises(ConfigException):
        production.create_production_runtime()

    load_config.assert_called_once_with()
    local_config.assert_not_called()


def test_production_app_factory_returns_composed_app(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    from fastapi import FastAPI

    from services.ai_sre_agent import production

    expected_app = FastAPI()
    factory = Mock(return_value=SimpleNamespace(app=expected_app))

    monkeypatch.setattr(
        production,
        "create_production_runtime",
        factory,
    )

    assert production.create_production_app() is expected_app
    factory.assert_called_once_with()
