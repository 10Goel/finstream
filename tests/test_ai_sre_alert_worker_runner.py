"""Tests for explicitly bounded durable alert execution."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.alert_worker_runner import (
    run_bounded_alert_worker,
)


def test_empty_inbox_stops_immediately():
    worker = Mock()
    worker.run_once.return_value = False

    result = run_bounded_alert_worker(worker)

    assert result == 0
    worker.run_once.assert_called_once()


def test_worker_stops_when_inbox_becomes_empty():
    worker = Mock()
    worker.run_once.side_effect = [True, True, False]

    result = run_bounded_alert_worker(
        worker,
        max_items=10,
    )

    assert result == 2
    assert worker.run_once.call_count == 3


def test_worker_respects_hard_batch_limit():
    worker = Mock()
    worker.run_once.return_value = True

    result = run_bounded_alert_worker(
        worker,
        max_items=3,
    )

    assert result == 3
    assert worker.run_once.call_count == 3


def test_investigation_failure_propagates():
    worker = Mock()
    worker.run_once.side_effect = RuntimeError("Investigation failed.")

    with pytest.raises(
        RuntimeError,
        match="Investigation failed",
    ):
        run_bounded_alert_worker(worker)

    worker.run_once.assert_called_once()


@pytest.mark.parametrize(
    "max_items",
    [0, -1, 101, True, 1.5, "10", None],
)
def test_invalid_limits_fail_before_execution(max_items):
    worker = Mock()

    with pytest.raises(ValueError):
        run_bounded_alert_worker(
            worker,
            max_items=max_items,
        )

    worker.run_once.assert_not_called()


def test_runner_does_not_recover_leases():
    worker = Mock()
    worker.run_once.return_value = False

    run_bounded_alert_worker(worker)

    worker.run_once.assert_called_once()
    worker.recover_expired.assert_not_called()
