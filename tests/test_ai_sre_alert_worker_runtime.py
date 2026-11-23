"""Tests for explicit durable worker construction."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.alert_worker_runtime import (
    create_runtime_alert_worker,
)


def make_components(tmp_path):
    return SimpleNamespace(
        alert_inbox=SQLiteAlertInbox(tmp_path / "worker-runtime.sqlite3"),
        investigation_service=Mock(),
    )


def test_worker_uses_composed_dependencies(tmp_path):
    components = make_components(tmp_path)

    worker = create_runtime_alert_worker(components)

    assert worker._inbox is components.alert_inbox
    assert worker._handler._service is components.investigation_service

    # Empty inbox: constructing or invoking the worker
    # must not trigger an investigation.
    assert worker.run_once() is False
    components.investigation_service.investigate.assert_not_called()


def test_missing_inbox_fails_closed(tmp_path):
    components = make_components(tmp_path)
    components.alert_inbox = None

    with pytest.raises(ValueError, match="alert inbox"):
        create_runtime_alert_worker(components)


def test_missing_investigation_service_fails_closed(tmp_path):
    components = make_components(tmp_path)
    components.investigation_service = None

    with pytest.raises(ValueError, match="investigation service"):
        create_runtime_alert_worker(components)


@pytest.mark.parametrize("lease_seconds", [0, -1, 3601])
def test_invalid_worker_lease_rejected(tmp_path, lease_seconds):
    components = make_components(tmp_path)

    with pytest.raises(ValueError, match="lease"):
        create_runtime_alert_worker(
            components,
            lease_seconds=lease_seconds,
        )
