"""Structural regression checks for orchestration deadlines."""

from __future__ import annotations

import ast
import inspect

from services.ai_sre_agent.investigation_deadline import (
    InvestigationDeadline,
)
from services.ai_sre_agent.investigation_service import (
    GuardedInvestigationService,
)
from services.ai_sre_agent.orchestrator import (
    ConstrainedIncidentOrchestrator,
)


def _method_tree(cls, method_name: str) -> ast.FunctionDef:
    source = inspect.getsource(getattr(cls, method_name))
    import textwrap

    tree = ast.parse(textwrap.dedent(source))
    method = tree.body[0]

    assert isinstance(method, ast.FunctionDef)
    return method


def test_deadline_type_is_available():
    assert inspect.isclass(InvestigationDeadline)


def test_orchestrator_accepts_optional_deadline():
    signature = inspect.signature(ConstrainedIncidentOrchestrator.investigate)

    assert "deadline" in signature.parameters
    assert signature.parameters["deadline"].default is None


def test_service_accepts_optional_deadline():
    signature = inspect.signature(GuardedInvestigationService.investigate)

    assert "deadline" in signature.parameters
    assert signature.parameters["deadline"].default is None


def test_orchestrator_contains_deadline_checkpoints():
    tree = _method_tree(
        ConstrainedIncidentOrchestrator,
        "investigate",
    )

    checkpoints = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "deadline"
        and node.func.attr == "checkpoint"
    ]

    assert len(checkpoints) >= 5


def test_service_forwards_deadline_to_orchestrator():
    tree = _method_tree(
        GuardedInvestigationService,
        "investigate",
    )

    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "investigate"
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == "_orchestrator"
    ]

    assert any(keyword.arg == "deadline" for call in calls for keyword in call.keywords)


def test_service_retains_legacy_call_path():
    tree = _method_tree(
        GuardedInvestigationService,
        "investigate",
    )

    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "investigate"
        and isinstance(node.func.value, ast.Attribute)
        and node.func.value.attr == "_orchestrator"
    ]

    assert any(
        not any(keyword.arg == "deadline" for keyword in call.keywords)
        for call in calls
    )
