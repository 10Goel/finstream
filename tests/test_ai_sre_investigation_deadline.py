"""Deterministic tests for cooperative investigation deadlines."""

from __future__ import annotations

import math

import pytest

from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_deadline_has_initial_budget():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        30.0,
        clock=clock,
    )

    assert deadline.remaining_seconds() == 30.0
    deadline.checkpoint()


def test_budget_decreases_without_sleeping():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        30.0,
        clock=clock,
    )

    clock.now += 12.0

    assert deadline.remaining_seconds() == 18.0
    deadline.checkpoint()


def test_exact_expiration_fails_closed():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        30.0,
        clock=clock,
    )

    clock.now += 30.0

    assert deadline.remaining_seconds() == 0.0

    with pytest.raises(InvestigationDeadlineExceeded):
        deadline.checkpoint()


def test_expired_budget_never_becomes_negative():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        10.0,
        clock=clock,
    )

    clock.now += 100.0

    assert deadline.remaining_seconds() == 0.0


def test_cancellation_rejects_active_investigation():
    clock = FakeClock()
    state = {"cancelled": False}

    deadline = InvestigationDeadline.after(
        30.0,
        clock=clock,
        cancelled=lambda: state["cancelled"],
    )

    deadline.checkpoint()

    state["cancelled"] = True

    with pytest.raises(InvestigationCancelled):
        deadline.checkpoint()


def test_cancellation_precedes_timeout():
    clock = FakeClock()

    deadline = InvestigationDeadline.after(
        10.0,
        clock=clock,
        cancelled=lambda: True,
    )

    clock.now += 20.0

    with pytest.raises(InvestigationCancelled):
        deadline.checkpoint()


@pytest.mark.parametrize(
    "seconds",
    [
        0,
        -1,
        True,
        None,
        "30",
        float("nan"),
        float("inf"),
        -float("inf"),
    ],
)
def test_invalid_duration_rejected(seconds):
    with pytest.raises(ValueError):
        InvestigationDeadline.after(seconds)


def test_invalid_clock_rejected():
    with pytest.raises(TypeError):
        InvestigationDeadline.after(10, clock=None)


def test_invalid_cancellation_callback_rejected():
    with pytest.raises(TypeError):
        InvestigationDeadline.after(
            10,
            cancelled=True,
        )


def test_nonfinite_clock_rejected():
    with pytest.raises(ValueError):
        InvestigationDeadline.after(
            10,
            clock=lambda: math.inf,
        )


def test_invalid_expiration_rejected():
    with pytest.raises(ValueError):
        InvestigationDeadline.after(
            10,
            clock=lambda: 1e308,
        )
