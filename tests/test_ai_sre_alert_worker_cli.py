"""Tests for explicit, bounded AI-SRE worker execution."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from services.ai_sre_agent import alert_worker_cli


def test_default_execution(monkeypatch, capsys):
    components = Mock()
    worker = Mock()

    runtime = Mock(return_value=components)
    factory = Mock(return_value=worker)
    runner = Mock(return_value=1)

    monkeypatch.setattr(
        alert_worker_cli,
        "create_production_runtime",
        runtime,
    )
    monkeypatch.setattr(
        alert_worker_cli,
        "create_runtime_alert_worker",
        factory,
    )
    monkeypatch.setattr(
        alert_worker_cli,
        "run_bounded_alert_worker",
        runner,
    )

    assert alert_worker_cli.main([]) == 0

    runtime.assert_called_once_with()
    factory.assert_called_once_with(
        components,
        lease_seconds=300.0,
        investigation_timeout_seconds=180.0,
    )
    runner.assert_called_once_with(
        worker,
        max_items=1,
    )

    assert "Processed 1 alert(s)." in capsys.readouterr().out


def test_explicit_limits(monkeypatch):
    components = Mock()
    worker = Mock()

    monkeypatch.setattr(
        alert_worker_cli,
        "create_production_runtime",
        Mock(return_value=components),
    )

    factory = Mock(return_value=worker)
    runner = Mock(return_value=3)

    monkeypatch.setattr(
        alert_worker_cli,
        "create_runtime_alert_worker",
        factory,
    )
    monkeypatch.setattr(
        alert_worker_cli,
        "run_bounded_alert_worker",
        runner,
    )

    assert (
        alert_worker_cli.main(
            [
                "--max-items",
                "3",
                "--lease-seconds",
                "120",
                "--investigation-timeout-seconds",
                "60",
            ]
        )
        == 0
    )

    factory.assert_called_once_with(
        components,
        lease_seconds=120.0,
        investigation_timeout_seconds=60.0,
    )
    runner.assert_called_once_with(
        worker,
        max_items=3,
    )


@pytest.mark.parametrize(
    "arguments",
    [
        ["--max-items", "0"],
        ["--max-items", "101"],
        ["--max-items", "invalid"],
        ["--lease-seconds", "0"],
        ["--lease-seconds", "-1"],
        ["--lease-seconds", "3601"],
        ["--lease-seconds", "nan"],
        ["--lease-seconds", "inf"],
        ["--lease-seconds", "invalid"],
    ],
)
def test_invalid_arguments_fail_before_runtime(
    monkeypatch,
    arguments,
):
    runtime = Mock()

    monkeypatch.setattr(
        alert_worker_cli,
        "create_production_runtime",
        runtime,
    )

    with pytest.raises(SystemExit) as error:
        alert_worker_cli.main(arguments)

    assert error.value.code == 2
    runtime.assert_not_called()


def test_worker_failure_propagates(monkeypatch):
    monkeypatch.setattr(
        alert_worker_cli,
        "create_production_runtime",
        Mock(return_value=Mock()),
    )
    monkeypatch.setattr(
        alert_worker_cli,
        "create_runtime_alert_worker",
        Mock(return_value=Mock()),
    )
    monkeypatch.setattr(
        alert_worker_cli,
        "run_bounded_alert_worker",
        Mock(side_effect=RuntimeError("Investigation failed.")),
    )

    with pytest.raises(RuntimeError, match="Investigation failed"):
        alert_worker_cli.main([])


def test_keyboard_interrupt_returns_130(
    monkeypatch,
    capsys,
):
    components = Mock()
    worker = Mock()

    monkeypatch.setattr(
        alert_worker_cli,
        "create_production_runtime",
        Mock(return_value=components),
    )
    monkeypatch.setattr(
        alert_worker_cli,
        "create_runtime_alert_worker",
        Mock(return_value=worker),
    )

    runner = Mock(side_effect=KeyboardInterrupt())

    monkeypatch.setattr(
        alert_worker_cli,
        "run_bounded_alert_worker",
        runner,
    )

    result = alert_worker_cli.main(["--max-items", "1"])

    assert result == 130

    runner.assert_called_once_with(
        worker,
        max_items=1,
    )

    output = capsys.readouterr()

    assert "interrupted" in output.err.lower()
    assert "Processed" not in output.out


def test_interruption_does_not_trigger_recovery(
    monkeypatch,
):
    components = Mock()
    worker = Mock()

    monkeypatch.setattr(
        alert_worker_cli,
        "create_production_runtime",
        Mock(return_value=components),
    )
    monkeypatch.setattr(
        alert_worker_cli,
        "create_runtime_alert_worker",
        Mock(return_value=worker),
    )
    monkeypatch.setattr(
        alert_worker_cli,
        "run_bounded_alert_worker",
        Mock(side_effect=KeyboardInterrupt()),
    )

    assert alert_worker_cli.main([]) == 130

    worker.recover_expired.assert_not_called()
