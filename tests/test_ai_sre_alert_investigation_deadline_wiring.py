"""Tests for fresh deadlines in durable alert investigations."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from services.ai_sre_agent.alert_investigation import (
    GuardedIncidentHandler,
)
from services.ai_sre_agent.alert_worker_runtime import (
    create_runtime_alert_worker,
)
from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
)


def make_handler(timeout=None):
    service = Mock()
    service.investigate.return_value = object()

    handler = GuardedIncidentHandler(
        service=service,
        deadline_seconds=timeout,
    )
    return handler, service


def invoke(handler):
    with patch(
        "services.ai_sre_agent.alert_investigation.reconstruct_incident",
        return_value=object(),
    ):
        handler({"test": "incident"})


def test_legacy_handler_has_no_deadline():
    handler, service = make_handler()

    invoke(handler)

    kwargs = service.investigate.call_args.kwargs
    assert "deadline" not in kwargs


def test_bounded_handler_receives_deadline():
    handler, service = make_handler(120.0)

    invoke(handler)

    kwargs = service.investigate.call_args.kwargs
    deadline = kwargs["deadline"]

    assert isinstance(deadline, InvestigationDeadline)
    assert 0 < deadline.remaining_seconds() <= 120.0


def test_each_investigation_receives_fresh_deadline():
    handler, service = make_handler(120.0)

    invoke(handler)
    invoke(handler)

    calls = service.investigate.call_args_list
    assert len(calls) == 2

    first = calls[0].kwargs["deadline"]
    second = calls[1].kwargs["deadline"]

    assert first is not second


@pytest.mark.parametrize(
    "timeout",
    [0, -1, True, float("nan"), float("inf"), "120"],
)
def test_invalid_deadline_rejected(timeout):
    with pytest.raises(ValueError):
        make_handler(timeout)


def test_worker_factory_accepts_bounded_deadline():
    components = SimpleNamespace(
        alert_inbox=Mock(),
        investigation_service=Mock(),
    )

    worker = create_runtime_alert_worker(
        components,
        lease_seconds=300.0,
        investigation_timeout_seconds=120.0,
    )

    assert worker._lease_seconds == 300.0
    assert worker._handler._deadline_seconds == 120.0


def test_worker_factory_rejects_timeout_exceeding_lease():
    components = SimpleNamespace(
        alert_inbox=Mock(),
        investigation_service=Mock(),
    )

    with pytest.raises(ValueError, match="shorter"):
        create_runtime_alert_worker(
            components,
            lease_seconds=120.0,
            investigation_timeout_seconds=120.0,
        )


def test_invalid_document_does_not_start_investigation():
    handler, service = make_handler(120.0)

    with pytest.raises(ValueError):
        handler({"invalid": "document"})

    service.investigate.assert_not_called()


def test_handler_failure_propagates():
    handler, service = make_handler(120.0)
    service.investigate.side_effect = RuntimeError("Investigation failed.")

    with pytest.raises(RuntimeError, match="Investigation failed"):
        invoke(handler)
