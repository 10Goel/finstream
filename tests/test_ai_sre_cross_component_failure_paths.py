"""Regression tests for cross-component AI-SRE failure paths."""

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.alert_worker import DurableAlertWorker
from services.ai_sre_agent.investigation.evidence_collector import (
    EvidenceCollector,
)
from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.models import ToolCallStatus
from services.ai_sre_agent.tools.prometheus import PrometheusQueryError


@pytest.mark.parametrize(
    "failure",
    [
        InvestigationCancelled("Synthetic cancellation"),
        InvestigationDeadlineExceeded("Synthetic expiry"),
    ],
)
def test_collector_propagates_deadline_failures(failure):
    first = Mock(side_effect=failure)
    second = Mock()

    collector = object.__new__(EvidenceCollector)
    collector._build_plan = Mock(
        return_value=[
            Mock(
                tool="prometheus",
                arguments={},
                operation=first,
            ),
            Mock(
                tool="prometheus",
                arguments={},
                operation=second,
            ),
        ]
    )

    incident = Mock(
        incident_id="inc-test",
        affected_service="api",
    )

    with pytest.raises(type(failure)):
        collector.collect(incident=incident)

    first.assert_called_once()
    second.assert_not_called()


def test_collector_records_ordinary_diagnostic_failure():
    first = Mock(side_effect=PrometheusQueryError("Synthetic failure"))

    collector = object.__new__(EvidenceCollector)
    collector._build_plan = Mock(
        return_value=[
            Mock(
                tool="prometheus",
                arguments={},
                operation=first,
            ),
        ]
    )

    incident = Mock(
        incident_id="inc-test",
        affected_service="api",
    )

    result = collector.collect(incident=incident)

    assert result.failed_tool_calls == 1
    assert len(result.evidence) == 0
    assert result.tool_calls[0].status is ToolCallStatus.FAILED


@pytest.mark.parametrize(
    "failure",
    [
        InvestigationCancelled("Synthetic cancellation"),
        InvestigationDeadlineExceeded("Synthetic expiry"),
    ],
)
def test_worker_never_completes_failed_investigation(failure):
    inbox = Mock()
    inbox.claim_next.return_value = {
        "fingerprint": "synthetic-fingerprint",
        "started_at": "2026-11-27T19:07:46+00:00",
        "lease_token": "synthetic-lease",
        "incident": {"synthetic": True},
    }
    inbox.fail_claim.return_value = True

    handler = Mock(side_effect=failure)

    worker = DurableAlertWorker(
        inbox=inbox,
        handler=handler,
        lease_seconds=300.0,
    )

    with pytest.raises(type(failure)):
        worker.run_once()

    inbox.fail_claim.assert_called_once_with(
        fingerprint="synthetic-fingerprint",
        started_at="2026-11-27T19:07:46+00:00",
        lease_token="synthetic-lease",
        retryable=False,
    )
    inbox.complete.assert_not_called()
