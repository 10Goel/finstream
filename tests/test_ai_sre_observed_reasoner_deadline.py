"""Deadline contract for the observed AI-SRE reasoner."""

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.observability.metrics import AiSreMetrics
from services.ai_sre_agent.observability.reasoner import ObservedReasoner


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_adapter(reasoner):
    return ObservedReasoner(
        reasoner=reasoner,
        metrics=AiSreMetrics(),
    )


def test_active_deadline_preserves_reasoner_contract():
    clock = FakeClock()
    reasoner = Mock()
    reasoner.select.return_value.abstained = True

    adapter = make_adapter(reasoner)
    constraints = Mock()

    deadline = InvestigationDeadline.after(
        30,
        clock=clock,
    )

    outcome = adapter.select(
        constraints=constraints,
        deadline=deadline,
    )

    assert outcome.abstained is True

    reasoner.select.assert_called_once_with(
        constraints=constraints,
        documentation_context=(),
        historical_context=(),
    )


def test_expired_deadline_prevents_selection():
    clock = FakeClock()
    reasoner = Mock()
    adapter = make_adapter(reasoner)

    deadline = InvestigationDeadline.after(
        10,
        clock=clock,
    )

    clock.now = 110.0

    with pytest.raises(InvestigationDeadlineExceeded):
        adapter.select(
            constraints=Mock(),
            deadline=deadline,
        )

    reasoner.select.assert_not_called()


def test_deadline_expiring_during_selection_rejects_result():
    clock = FakeClock()
    reasoner = Mock()

    def select(**kwargs):
        del kwargs
        clock.now = 120.0
        return Mock(abstained=False)

    reasoner.select.side_effect = select

    adapter = make_adapter(reasoner)

    deadline = InvestigationDeadline.after(
        10,
        clock=clock,
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        adapter.select(
            constraints=Mock(),
            deadline=deadline,
        )

    reasoner.select.assert_called_once()
