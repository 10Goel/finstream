"""Tests for controlled internal investigation execution."""

from types import SimpleNamespace

import pytest

from services.ai_sre_agent.execution import (
    InvestigationUnavailableError,
    run_internal_investigation,
)
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.runtime import create_app


class FakeOrchestrator:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = []

    def investigate(self, *, incident):
        self.calls.append(incident)

        if self.error is not None:
            raise self.error

        return self.result


def test_rejects_unconfigured_runtime():
    app = create_app()

    with pytest.raises(InvestigationUnavailableError):
        run_internal_investigation(
            app=app,
            incident=object(),
        )


def test_rejects_invalid_incident_before_execution():
    orchestrator = FakeOrchestrator()

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    app = create_app(investigation_service=service)

    with pytest.raises(TypeError):
        run_internal_investigation(
            app=app,
            incident=object(),
        )

    assert orchestrator.calls == []


def test_preserves_guarded_orchestrator_exception():
    original = RuntimeError("diagnostics failed")
    orchestrator = FakeOrchestrator(error=original)

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    app = create_app(investigation_service=service)

    # Bypass only the input type check to isolate
    # error propagation using a test-local override.
    from unittest.mock import patch

    with (
        patch(
            "services.ai_sre_agent.execution.Incident",
            object,
        ),
        pytest.raises(RuntimeError) as exc,
    ):
        run_internal_investigation(
            app=app,
            incident=object(),
        )

    assert exc.value is original
    assert len(orchestrator.calls) == 1


def test_preserves_successful_orchestrator_result():
    expected = SimpleNamespace(incident_id="case-001")
    orchestrator = FakeOrchestrator(result=expected)

    service = GuardedInvestigationService(
        orchestrator=orchestrator,
    )

    app = create_app(investigation_service=service)

    from unittest.mock import patch

    with patch(
        "services.ai_sre_agent.execution.Incident",
        object,
    ):
        actual = run_internal_investigation(
            app=app,
            incident=object(),
        )

    assert actual is expected
    assert len(orchestrator.calls) == 1
