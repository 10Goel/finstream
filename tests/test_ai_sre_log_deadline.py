"""Regression tests for deadline-aware Kubernetes log diagnostics."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from kubernetes.client import ApiException

from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.scoped_deadline_provider import (
    investigation_deadline_scope,
)
from services.ai_sre_agent.tools.logs import (
    LogDiagnosticError,
    LogInvestigationTool,
)


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_tool(with_pod=True):
    core = MagicMock()
    pods = []

    if with_pod:
        pods.append(
            SimpleNamespace(
                metadata=SimpleNamespace(
                    name="api-test",
                    creation_timestamp=None,
                )
            )
        )

    core.list_namespaced_pod.return_value = SimpleNamespace(items=pods)
    core.read_namespaced_pod_log.return_value = "2026-11-30T00:00:00Z test"

    return LogInvestigationTool(core), core


def collect(tool):
    return tool.get_recent_logs(
        incident_id="inc-test",
        service="api",
    )


def test_no_deadline_preserves_transport_timeouts():
    tool, core = make_tool()

    collect(tool)

    assert core.list_namespaced_pod.call_args.kwargs["_request_timeout"] == (3, 10)

    assert core.read_namespaced_pod_log.call_args.kwargs["_request_timeout"] == (3, 10)


def test_active_deadline_bounds_both_requests():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(2.0, clock=clock)
    tool, core = make_tool()

    with investigation_deadline_scope(deadline):
        collect(tool)

    for request in (
        core.list_namespaced_pod,
        core.read_namespaced_pod_log,
    ):
        connect, read = request.call_args.kwargs["_request_timeout"]
        assert 0 < connect <= 2.0
        assert 0 < read <= 2.0


def test_expired_deadline_prevents_pod_listing():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(1.0, clock=clock)
    clock.now += 2.0

    tool, core = make_tool()

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        collect(tool)

    core.list_namespaced_pod.assert_not_called()
    core.read_namespaced_pod_log.assert_not_called()


def test_cancelled_deadline_prevents_pod_listing():
    deadline = InvestigationDeadline.after(
        30.0,
        cancelled=lambda: True,
    )
    tool, core = make_tool()

    with (
        pytest.raises(InvestigationCancelled),
        investigation_deadline_scope(deadline),
    ):
        collect(tool)

    core.list_namespaced_pod.assert_not_called()


def test_expiration_during_listing_prevents_log_read():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(2.0, clock=clock)
    tool, core = make_tool()

    original = core.list_namespaced_pod.return_value

    def slow_listing(**kwargs):
        del kwargs
        clock.now += 3.0
        return original

    core.list_namespaced_pod.side_effect = slow_listing

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        collect(tool)

    core.list_namespaced_pod.assert_called_once()
    core.read_namespaced_pod_log.assert_not_called()


def test_expiration_during_log_read_rejects_result():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(2.0, clock=clock)
    tool, core = make_tool()

    def slow_read(**kwargs):
        del kwargs
        clock.now += 3.0
        return "stale log"

    core.read_namespaced_pod_log.side_effect = slow_read

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        collect(tool)

    core.read_namespaced_pod_log.assert_called_once()


def test_transport_failure_without_deadline_is_wrapped():
    tool, core = make_tool()
    core.read_namespaced_pod_log.side_effect = ApiException(status=503)

    with pytest.raises(LogDiagnosticError):
        collect(tool)


def test_expired_deadline_takes_priority_over_transport_failure():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(2.0, clock=clock)
    tool, core = make_tool()

    def failed_read(**kwargs):
        del kwargs
        clock.now += 3.0
        raise ApiException(status=503)

    core.read_namespaced_pod_log.side_effect = failed_read

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        collect(tool)


def test_expiration_during_empty_listing_rejects_result():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(2.0, clock=clock)
    tool, core = make_tool(with_pod=False)

    original = core.list_namespaced_pod.return_value

    def slow_listing(**kwargs):
        del kwargs
        clock.now += 3.0
        return original

    core.list_namespaced_pod.side_effect = slow_listing

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        collect(tool)

    core.read_namespaced_pod_log.assert_not_called()
