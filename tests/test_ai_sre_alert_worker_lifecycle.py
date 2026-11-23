"""Tests for explicit durable alert worker lifecycle control."""

from __future__ import annotations

import threading
from unittest.mock import Mock

import pytest

from services.ai_sre_agent.alert_worker import DurableAlertWorker
from services.ai_sre_agent.alert_worker_lifecycle import (
    ControlledAlertWorker,
)


def make_controller(run_once=None):
    inbox = Mock()
    handler = Mock()

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=handler,
    )

    worker.run_once = (
        Mock(side_effect=run_once) if run_once is not None else Mock(return_value=False)
    )

    return ControlledAlertWorker(worker=worker), worker


def test_constructor_does_not_start_worker():
    controller, worker = make_controller()

    assert controller.is_shutdown is False
    worker.run_once.assert_not_called()


def test_empty_worker_returns_zero():
    controller, worker = make_controller()

    assert controller.run(max_items=5) == 0
    worker.run_once.assert_called_once()


def test_bounded_execution():
    controller, worker = make_controller([True, True, True, True])

    assert controller.run(max_items=3) == 3
    assert worker.run_once.call_count == 3


def test_shutdown_rejects_new_runs():
    controller, worker = make_controller()

    controller.shutdown()

    assert controller.is_shutdown is True

    with pytest.raises(RuntimeError, match="shut down"):
        controller.run()

    worker.run_once.assert_not_called()


def test_shutdown_stops_between_claims():
    controller, worker = make_controller()

    def run_once():
        controller.shutdown()
        return True

    worker.run_once.side_effect = run_once

    assert controller.run(max_items=10) == 1
    worker.run_once.assert_called_once()


def test_handler_exception_propagates():
    controller, worker = make_controller(RuntimeError("investigation failed"))

    with pytest.raises(RuntimeError, match="investigation failed"):
        controller.run()

    worker.run_once.assert_called_once()


def test_repeated_explicit_runs_allowed():
    controller, worker = make_controller()

    assert controller.run() == 0
    assert controller.run() == 0

    assert worker.run_once.call_count == 2


@pytest.mark.parametrize(
    "value",
    [0, -1, 101, True, 1.5, "10", None],
)
def test_invalid_limits_rejected(value):
    controller, worker = make_controller()

    with pytest.raises(ValueError):
        controller.run(max_items=value)

    worker.run_once.assert_not_called()


def test_overlapping_runs_rejected():
    entered = threading.Event()
    release = threading.Event()
    results = []
    errors = []

    def blocking_claim():
        entered.set()
        if not release.wait(timeout=5):
            raise RuntimeError("Test synchronization timed out.")
        return False

    controller, worker = make_controller(blocking_claim)

    def first_run():
        try:
            results.append(controller.run())
        except RuntimeError as exc:
            errors.append(exc)

    thread = threading.Thread(target=first_run)
    thread.start()

    try:
        assert entered.wait(timeout=5)

        with pytest.raises(RuntimeError, match="already running"):
            controller.run()
    finally:
        release.set()
        thread.join(timeout=5)

    assert not thread.is_alive()
    assert errors == []
    assert results == [0]
    worker.run_once.assert_called_once()


def test_lock_released_after_failure():
    controller, worker = make_controller([ValueError("failed"), False])

    with pytest.raises(ValueError, match="failed"):
        controller.run()

    assert controller.run() == 0
    assert worker.run_once.call_count == 2
