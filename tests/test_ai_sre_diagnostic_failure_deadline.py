"""Deadline classification for diagnostic transport failures."""

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.investigation.evidence_collector import (
    EvidenceCollector,
    _DiagnosticStep,
)
from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.models import ToolCallStatus
from services.ai_sre_agent.tools.prometheus import PrometheusQueryError


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_collector(operation, next_operation=None):
    collector = object.__new__(EvidenceCollector)

    steps = [
        _DiagnosticStep(
            tool="prometheus",
            operation=operation,
        )
    ]

    if next_operation is not None:
        steps.append(
            _DiagnosticStep(
                tool="prometheus",
                operation=next_operation,
            )
        )

    collector._build_plan = Mock(return_value=steps)
    return collector


def make_incident():
    return Mock(
        incident_id="inc-test",
        affected_service="api",
    )


def test_ordinary_transport_failure_is_recorded():
    operation = Mock(side_effect=PrometheusQueryError("Synthetic transport failure"))

    collector = make_collector(operation)

    result = collector.collect(
        incident=make_incident(),
    )

    assert result.failed_tool_calls == 1
    assert result.successful_tool_calls == 0
    assert result.tool_calls[0].status is ToolCallStatus.FAILED

    operation.assert_called_once()


def test_expiry_during_transport_failure_stops_collection():
    clock = FakeClock()

    deadline = InvestigationDeadline.after(
        10.0,
        clock=clock,
    )

    def failing_operation(**kwargs):
        del kwargs
        clock.now += 11.0

        raise PrometheusQueryError("Synthetic transport timeout")

    next_operation = Mock()

    collector = make_collector(
        failing_operation,
        next_operation,
    )

    with pytest.raises(InvestigationDeadlineExceeded):
        collector.collect(
            incident=make_incident(),
            deadline=deadline,
        )

    next_operation.assert_not_called()


def test_cancellation_during_transport_failure_stops_collection():
    cancelled = [False]

    deadline = InvestigationDeadline.after(
        30.0,
        cancelled=lambda: cancelled[0],
    )

    def failing_operation(**kwargs):
        del kwargs
        cancelled[0] = True

        raise PrometheusQueryError("Synthetic cancelled transport")

    next_operation = Mock()

    collector = make_collector(
        failing_operation,
        next_operation,
    )

    with pytest.raises(InvestigationCancelled):
        collector.collect(
            incident=make_incident(),
            deadline=deadline,
        )

    next_operation.assert_not_called()
