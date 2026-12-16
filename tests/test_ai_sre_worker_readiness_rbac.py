"""Regression tests for AI-SRE worker RBAC readiness checks."""

from __future__ import annotations

import subprocess
from unittest.mock import patch

import pytest

from scripts import ai_sre_worker_execution_readiness as readiness


@pytest.mark.parametrize(
    ("returncode", "output", "expected"),
    [
        (0, "yes\n", True),
        (1, "no\n", False),
        (0, " YES \n", True),
        (1, " NO \n", False),
    ],
)
def test_authorization_results(
    returncode,
    output,
    expected,
):
    result = subprocess.CompletedProcess(
        args=[],
        returncode=returncode,
        stdout=output,
        stderr="",
    )

    with patch.object(
        readiness.subprocess,
        "run",
        return_value=result,
    ) as run:
        assert (
            readiness.can_i(
                "get",
                "secrets",
            )
            is expected
        )

    run.assert_called_once()

    kwargs = run.call_args.kwargs

    assert kwargs["check"] is False
    assert kwargs["capture_output"] is True
    assert kwargs["timeout"] == 30


@pytest.mark.parametrize(
    ("returncode", "output"),
    [
        (2, ""),
        (1, ""),
        (0, "no"),
        (1, "yes"),
        (0, "unexpected"),
    ],
)
def test_invalid_authorization_results_fail_closed(
    returncode,
    output,
):
    result = subprocess.CompletedProcess(
        args=[],
        returncode=returncode,
        stdout=output,
        stderr="authorization error",
    )

    with (
        patch.object(
            readiness.subprocess,
            "run",
            return_value=result,
        ),
        pytest.raises(
            RuntimeError,
            match="RBAC authorization check failed",
        ),
    ):
        readiness.can_i(
            "get",
            "secrets",
        )


def test_pod_log_uses_subresource_authorization():
    result = subprocess.CompletedProcess(
        args=[],
        returncode=0,
        stdout="yes\n",
        stderr="",
    )

    with patch.object(
        readiness.subprocess,
        "run",
        return_value=result,
    ) as run:
        assert readiness.can_i(
            "get",
            "pods",
            subresource="log",
        )

    arguments = run.call_args.args[0]

    assert "pods" in arguments
    assert "--subresource=log" in arguments


def test_subprocess_failure_is_not_accepted():
    with (
        patch.object(
            readiness.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired(
                cmd=["kubectl"],
                timeout=30,
            ),
        ),
        pytest.raises(
            subprocess.TimeoutExpired,
        ),
    ):
        readiness.can_i(
            "get",
            "secrets",
        )
