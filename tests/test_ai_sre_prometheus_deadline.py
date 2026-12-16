"""Regression tests for deadline-aware Prometheus HTTP requests."""

import io
import json

import pytest

from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.scoped_deadline_provider import (
    investigation_deadline_scope,
)
from services.ai_sre_agent.tools import prometheus as prometheus_module
from services.ai_sre_agent.tools.prometheus import (
    PrometheusDiagnosticTool,
)


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_response():
    payload = {
        "status": "success",
        "data": {
            "resultType": "vector",
            "result": [],
        },
    }
    return io.BytesIO(json.dumps(payload).encode())


def test_without_deadline_preserves_configured_timeout(monkeypatch):
    seen = []

    def fake_urlopen(url, *, timeout):
        seen.append((url, timeout))
        return make_response()

    monkeypatch.setattr(prometheus_module, "urlopen", fake_urlopen)

    tool = PrometheusDiagnosticTool(
        "http://prometheus:9090",
        timeout_seconds=5.0,
    )

    tool.get_service_health(
        incident_id="inc-test",
        service="api",
    )

    assert len(seen) == 1
    assert seen[0][1] == 5.0


def test_active_deadline_bounds_http_timeout(monkeypatch):
    seen = []
    clock = FakeClock()

    def fake_urlopen(url, *, timeout):
        seen.append(timeout)
        return make_response()

    monkeypatch.setattr(prometheus_module, "urlopen", fake_urlopen)

    tool = PrometheusDiagnosticTool(
        "http://prometheus:9090",
        timeout_seconds=5.0,
    )

    deadline = InvestigationDeadline.after(
        2.0,
        clock=clock,
    )

    with investigation_deadline_scope(deadline):
        tool.get_service_health(
            incident_id="inc-test",
            service="api",
        )

    assert len(seen) == 1
    assert 0 < seen[0] <= 2.0


def test_expired_deadline_prevents_http_request(monkeypatch):
    calls = []
    clock = FakeClock()

    def fake_urlopen(url, *, timeout):
        calls.append((url, timeout))
        return make_response()

    monkeypatch.setattr(prometheus_module, "urlopen", fake_urlopen)

    tool = PrometheusDiagnosticTool(
        "http://prometheus:9090",
    )

    deadline = InvestigationDeadline.after(
        2.0,
        clock=clock,
    )

    with investigation_deadline_scope(deadline):
        clock.now += 3.0

        with pytest.raises(InvestigationDeadlineExceeded):
            tool.get_service_health(
                incident_id="inc-test",
                service="api",
            )

    assert calls == []


def test_cancelled_deadline_prevents_http_request(monkeypatch):
    calls = []
    cancelled = [False]

    def fake_urlopen(url, *, timeout):
        calls.append((url, timeout))
        return make_response()

    monkeypatch.setattr(prometheus_module, "urlopen", fake_urlopen)

    tool = PrometheusDiagnosticTool(
        "http://prometheus:9090",
    )

    deadline = InvestigationDeadline.after(
        10.0,
        cancelled=lambda: cancelled[0],
    )

    with investigation_deadline_scope(deadline):
        cancelled[0] = True

        with pytest.raises(InvestigationCancelled):
            tool.get_service_health(
                incident_id="inc-test",
                service="api",
            )

    assert calls == []


def test_injected_requester_retains_legacy_signature():
    calls = []

    def request_json(url):
        calls.append(url)
        return {
            "status": "success",
            "data": {
                "resultType": "vector",
                "result": [],
            },
        }

    tool = PrometheusDiagnosticTool(
        "http://prometheus:9090",
        request_json=request_json,
    )

    tool.get_service_health(
        incident_id="inc-test",
        service="api",
    )

    assert len(calls) == 1
    assert calls[0].startswith("http://prometheus:9090/")
