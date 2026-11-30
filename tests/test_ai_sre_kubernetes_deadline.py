"""Regression tests for Kubernetes diagnostic deadlines."""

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
from services.ai_sre_agent.tools.kubernetes import (
    KubernetesDiagnosticError,
    KubernetesDiagnosticTool,
)


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


CASES = (
    ("get_deployment_status", "read_namespaced_deployment"),
    ("get_pods", "list_namespaced_pod"),
    ("get_restart_count", "list_namespaced_pod"),
    ("get_recent_events", "list_namespaced_event"),
)


@pytest.mark.parametrize("method_name,api_name", CASES)
def test_active_deadline_bounds_transport(method_name, api_name):
    clock = FakeClock()
    deadline = InvestigationDeadline.after(2.0, clock=clock)

    core = MagicMock()
    apps = MagicMock()

    api = apps if method_name == "get_deployment_status" else core

    request = getattr(api, api_name)
    request.side_effect = ApiException(status=503)

    tool = KubernetesDiagnosticTool(core, apps)

    with (
        investigation_deadline_scope(deadline),
        pytest.raises(KubernetesDiagnosticError),
    ):
        getattr(tool, method_name)(
            incident_id="inc-test",
            service="producer",
        )

    request.assert_called_once()

    timeout = request.call_args.kwargs["_request_timeout"]

    assert len(timeout) == 2
    assert 0 < timeout[0] <= 2.0
    assert 0 < timeout[1] <= 2.0


@pytest.mark.parametrize("method_name,api_name", CASES)
def test_expired_deadline_blocks_api_call(method_name, api_name):
    clock = FakeClock()
    deadline = InvestigationDeadline.after(2.0, clock=clock)

    core = MagicMock()
    apps = MagicMock()

    tool = KubernetesDiagnosticTool(core, apps)

    clock.now += 2.0

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        getattr(tool, method_name)(
            incident_id="inc-test",
            service="producer",
        )

    getattr(
        core if method_name != "get_deployment_status" else apps, api_name
    ).assert_not_called()


@pytest.mark.parametrize("method_name,api_name", CASES)
def test_cancelled_deadline_blocks_api_call(method_name, api_name):
    deadline = InvestigationDeadline.after(
        30.0,
        cancelled=lambda: True,
    )

    core = MagicMock()
    apps = MagicMock()

    tool = KubernetesDiagnosticTool(core, apps)

    with (
        pytest.raises(InvestigationCancelled),
        investigation_deadline_scope(deadline),
    ):
        getattr(tool, method_name)(
            incident_id="inc-test",
            service="producer",
        )

    getattr(
        core if method_name != "get_deployment_status" else apps, api_name
    ).assert_not_called()
