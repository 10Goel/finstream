"""Tests for explicit SIGTERM shutdown handling."""

from __future__ import annotations

import signal
from unittest.mock import Mock

import pytest

from services.ai_sre_agent.alert_worker_shutdown import (
    WorkerTerminationRequested,
    sigterm_shutdown_scope,
)


def test_sigterm_raises_termination_request(
    monkeypatch,
):
    previous = Mock()
    installed = {}

    def fake_signal(signum, handler):
        assert signum == signal.SIGTERM
        installed["handler"] = handler
        return previous

    signal_mock = Mock(side_effect=fake_signal)

    monkeypatch.setattr(
        signal,
        "signal",
        signal_mock,
    )

    with pytest.raises(WorkerTerminationRequested), sigterm_shutdown_scope():
        installed["handler"](
            signal.SIGTERM,
            None,
        )

    assert signal_mock.call_count == 2
    assert signal_mock.call_args.args == (
        signal.SIGTERM,
        previous,
    )


def test_normal_exit_restores_handler(
    monkeypatch,
):
    previous = Mock()
    signal_mock = Mock(return_value=previous)

    monkeypatch.setattr(
        signal,
        "signal",
        signal_mock,
    )

    with sigterm_shutdown_scope():
        assert signal_mock.call_count == 1

    assert signal_mock.call_count == 2
    assert signal_mock.call_args.args == (
        signal.SIGTERM,
        previous,
    )


def test_exception_restores_handler(
    monkeypatch,
):
    previous = Mock()
    signal_mock = Mock(return_value=previous)

    monkeypatch.setattr(
        signal,
        "signal",
        signal_mock,
    )

    with pytest.raises(ValueError, match="test"), sigterm_shutdown_scope():
        raise ValueError("test")

    assert signal_mock.call_count == 2
    assert signal_mock.call_args.args == (
        signal.SIGTERM,
        previous,
    )


def test_termination_not_caught_as_normal_exception():
    assert not issubclass(
        WorkerTerminationRequested,
        Exception,
    )


def test_non_main_thread_rejected(monkeypatch):
    from services.ai_sre_agent import (
        alert_worker_shutdown,
    )

    fake_worker = object()

    monkeypatch.setattr(
        alert_worker_shutdown.threading,
        "current_thread",
        lambda: fake_worker,
    )

    with pytest.raises(RuntimeError, match="main thread"), sigterm_shutdown_scope():
        pytest.fail("Scope must not start.")
