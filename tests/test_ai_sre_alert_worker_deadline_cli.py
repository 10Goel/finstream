"""Regression tests for worker CLI deadline safety."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from services.ai_sre_agent import alert_worker_cli


@pytest.mark.parametrize(
    ("lease", "timeout"),
    [
        ("100", "180"),
        ("180", "180"),
        ("60", "120"),
    ],
)
def test_invalid_deadline_rejected_before_runtime(
    monkeypatch,
    lease,
    timeout,
):
    runtime = Mock()

    monkeypatch.setattr(
        alert_worker_cli,
        "create_production_runtime",
        runtime,
    )

    with pytest.raises(SystemExit) as exc:
        alert_worker_cli.main(
            [
                "--lease-seconds",
                lease,
                "--investigation-timeout-seconds",
                timeout,
            ]
        )

    assert exc.value.code == 2

    runtime.assert_not_called()
