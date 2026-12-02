"""Regression coverage for Prometheus deadline propagation."""

import pytest

from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.tools.prometheus import (
    PrometheusDiagnosticTool,
    PrometheusQueryError,
)


@pytest.mark.parametrize(
    "failure",
    [
        InvestigationCancelled("cancelled"),
        InvestigationDeadlineExceeded("expired"),
    ],
)
def test_deadline_exceptions_propagate_unchanged(failure):
    def requester(url):
        del url
        raise failure

    tool = PrometheusDiagnosticTool(
        base_url="http://localhost:9090",
        request_json=requester,
    )

    with pytest.raises(type(failure)) as captured:
        tool._instant_query("up")

    assert captured.value is failure


def test_generic_transport_failure_is_wrapped():
    def requester(url):
        del url
        raise OSError("synthetic network failure")

    tool = PrometheusDiagnosticTool(
        base_url="http://localhost:9090",
        request_json=requester,
    )

    with pytest.raises(PrometheusQueryError):
        tool._instant_query("up")
