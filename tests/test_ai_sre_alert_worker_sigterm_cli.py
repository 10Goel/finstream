"""Tests for SIGTERM-aware worker CLI integration."""

from __future__ import annotations

import signal
from unittest.mock import Mock

import pytest

from services.ai_sre_agent import alert_worker_sigterm_cli
from services.ai_sre_agent.alert_worker_shutdown import (
    WorkerTerminationRequested,
)


def test_normal_completion_returns_success(monkeypatch):
    worker = Mock(return_value=0)

    monkeypatch.setattr(
        alert_worker_sigterm_cli,
        "worker_main",
        worker,
    )

    assert alert_worker_sigterm_cli.main() == 0
    worker.assert_called_once_with()


def test_none_result_returns_success(monkeypatch):
    worker = Mock(return_value=None)

    monkeypatch.setattr(
        alert_worker_sigterm_cli,
        "worker_main",
        worker,
    )

    assert alert_worker_sigterm_cli.main() == 0


def test_existing_failure_exit_code_preserved(monkeypatch):
    worker = Mock(return_value=2)

    monkeypatch.setattr(
        alert_worker_sigterm_cli,
        "worker_main",
        worker,
    )

    assert alert_worker_sigterm_cli.main() == 2


def test_sigterm_returns_143(monkeypatch):
    worker = Mock(
        side_effect=WorkerTerminationRequested("Worker termination requested.")
    )

    monkeypatch.setattr(
        alert_worker_sigterm_cli,
        "worker_main",
        worker,
    )

    assert alert_worker_sigterm_cli.main() == 143
    worker.assert_called_once_with()


def test_normal_runtime_error_propagates(monkeypatch):
    worker = Mock(side_effect=RuntimeError("Investigation failed."))

    monkeypatch.setattr(
        alert_worker_sigterm_cli,
        "worker_main",
        worker,
    )

    with pytest.raises(
        RuntimeError,
        match="Investigation failed",
    ):
        alert_worker_sigterm_cli.main()


def test_signal_handler_restored_after_execution(
    monkeypatch,
):
    previous = Mock()
    signal_mock = Mock(return_value=previous)

    monkeypatch.setattr(
        signal,
        "signal",
        signal_mock,
    )

    monkeypatch.setattr(
        alert_worker_sigterm_cli,
        "worker_main",
        Mock(return_value=0),
    )

    assert alert_worker_sigterm_cli.main() == 0

    assert signal_mock.call_count == 2

    assert signal_mock.call_args.args == (
        signal.SIGTERM,
        previous,
    )


def test_real_handler_converts_sigterm_to_exit_code(
    monkeypatch,
):
    installed = {}
    previous = Mock()

    def fake_signal(signum, handler):
        assert signum == signal.SIGTERM
        installed["handler"] = handler
        return previous

    monkeypatch.setattr(
        signal,
        "signal",
        fake_signal,
    )

    def simulated_worker():
        installed["handler"](
            signal.SIGTERM,
            None,
        )
        pytest.fail("Worker continued after SIGTERM.")

    monkeypatch.setattr(
        alert_worker_sigterm_cli,
        "worker_main",
        simulated_worker,
    )

    assert alert_worker_sigterm_cli.main() == 143
    assert installed["handler"] is previous
