"""Regression tests for deadline-aware diagnostic timeout budgets."""

import pytest

from services.ai_sre_agent.diagnostic_timeout import (
    effective_diagnostic_timeout,
)
from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)


def test_no_deadline_preserves_configured_timeout():
    assert effective_diagnostic_timeout(5.0) == 5.0


def test_remaining_deadline_limits_timeout():
    now = [100.0]
    deadline = InvestigationDeadline.after(
        2.0,
        clock=lambda: now[0],
    )

    assert (
        effective_diagnostic_timeout(
            5.0,
            deadline=deadline,
        )
        == 2.0
    )


def test_configured_timeout_remains_lower_bound():
    deadline = InvestigationDeadline.after(
        30.0,
        clock=lambda: 100.0,
    )

    assert (
        effective_diagnostic_timeout(
            5.0,
            deadline=deadline,
        )
        == 5.0
    )


def test_expired_deadline_rejects_request():
    now = [100.0]
    deadline = InvestigationDeadline.after(
        2.0,
        clock=lambda: now[0],
    )

    now[0] = 102.0

    with pytest.raises(InvestigationDeadlineExceeded):
        effective_diagnostic_timeout(
            5.0,
            deadline=deadline,
        )


def test_cancelled_deadline_rejects_request():
    cancelled = [False]
    deadline = InvestigationDeadline.after(
        30.0,
        cancelled=lambda: cancelled[0],
    )

    cancelled[0] = True

    with pytest.raises(InvestigationCancelled):
        effective_diagnostic_timeout(
            5.0,
            deadline=deadline,
        )


@pytest.mark.parametrize(
    "value",
    [0, -1, True, float("inf"), float("nan")],
)
def test_invalid_timeout_is_rejected(value):
    with pytest.raises(ValueError):
        effective_diagnostic_timeout(value)
