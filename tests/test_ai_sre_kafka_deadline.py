"""Regression tests for deadline-bounded Kafka diagnostics."""

from unittest.mock import Mock

import pytest

from services.ai_sre_agent.investigation_deadline import (
    InvestigationCancelled,
    InvestigationDeadline,
    InvestigationDeadlineExceeded,
)
from services.ai_sre_agent.scoped_deadline_provider import (
    investigation_deadline_scope,
)
from services.ai_sre_agent.tools.kafka import (
    KafkaDiagnosticError,
    KafkaDiagnosticTool,
)


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def make_tool(admin):
    return KafkaDiagnosticTool(
        "kafka:9092",
        timeout_seconds=5.0,
        admin_client=admin,
    )


def test_no_deadline_preserves_configured_timeout():
    tool = make_tool(Mock())

    assert tool._request_timeout() == 5.0


def test_active_deadline_bounds_timeout():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        2.0,
        clock=clock,
    )

    tool = make_tool(Mock())

    with investigation_deadline_scope(deadline):
        timeout = tool._request_timeout()

    assert 0 < timeout <= 2.0


def test_expired_deadline_blocks_request():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        1.0,
        clock=clock,
    )

    clock.now += 1.0

    tool = make_tool(Mock())

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        tool._request_timeout()


def test_cancelled_deadline_blocks_request():
    deadline = InvestigationDeadline.after(
        10.0,
        cancelled=lambda: True,
    )

    tool = make_tool(Mock())

    with (
        pytest.raises(InvestigationCancelled),
        investigation_deadline_scope(deadline),
    ):
        tool._request_timeout()


def test_future_wait_uses_remaining_budget():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        2.0,
        clock=clock,
    )

    tool = make_tool(Mock())
    future = Mock()
    future.result.return_value = "completed"

    with investigation_deadline_scope(deadline):
        result = tool._future_result(
            future,
            "test operation",
        )

    assert result == "completed"

    timeout = future.result.call_args.kwargs["timeout"]
    assert 0 < timeout <= 2.0


@pytest.mark.parametrize(
    ("method_name", "admin_name", "kwargs"),
    [
        ("check_broker_health", "list_topics", {}),
        (
            "get_topic_metadata",
            "list_topics",
            {"topic": "transactions"},
        ),
        (
            "get_consumer_group_state",
            "describe_consumer_groups",
            {},
        ),
        (
            "get_consumer_lag",
            "list_consumer_group_offsets",
            {},
        ),
    ],
)
def test_admin_requests_use_deadline_budget(
    method_name,
    admin_name,
    kwargs,
):
    clock = FakeClock()
    deadline = InvestigationDeadline.after(
        2.0,
        clock=clock,
    )

    admin = Mock()
    operation = getattr(admin, admin_name)
    operation.side_effect = RuntimeError("Synthetic transport failure")

    tool = make_tool(admin)

    with (
        investigation_deadline_scope(deadline),
        pytest.raises(KafkaDiagnosticError),
    ):
        getattr(tool, method_name)(
            incident_id="inc-test",
            **kwargs,
        )

    request_kwargs = operation.call_args.kwargs
    timeout = request_kwargs.get(
        "timeout",
        request_kwargs.get("request_timeout"),
    )

    assert timeout is not None
    assert 0 < timeout <= 2.0


def test_expired_deadline_during_future_failure_propagates():
    clock = FakeClock()
    deadline = InvestigationDeadline.after(2.0, clock=clock)

    future = Mock()

    def fail_after_expiration(*, timeout):
        assert 0 < timeout <= 2.0
        clock.now += 3.0
        raise TimeoutError("Synthetic Kafka timeout")

    future.result.side_effect = fail_after_expiration

    tool = make_tool(Mock())

    with (
        pytest.raises(InvestigationDeadlineExceeded),
        investigation_deadline_scope(deadline),
    ):
        tool._future_result(future, "test operation")

    future.result.assert_called_once()


def test_cancellation_during_transport_failure_propagates():
    cancelled = [False]

    deadline = InvestigationDeadline.after(
        30.0,
        cancelled=lambda: cancelled[0],
    )

    admin = Mock()

    def fail_after_cancellation(**kwargs):
        assert kwargs["timeout"] > 0
        cancelled[0] = True
        raise RuntimeError("Synthetic Kafka transport failure")

    admin.list_topics.side_effect = fail_after_cancellation
    tool = make_tool(admin)

    with (
        pytest.raises(InvestigationCancelled),
        investigation_deadline_scope(deadline),
    ):
        tool.check_broker_health(incident_id="inc-test")

    admin.list_topics.assert_called_once()


def test_deadline_exception_from_transport_is_preserved():
    admin = Mock()
    admin.list_topics.side_effect = InvestigationDeadlineExceeded(
        "Synthetic deadline expiration"
    )

    tool = make_tool(admin)

    with pytest.raises(InvestigationDeadlineExceeded):
        tool.check_broker_health(incident_id="inc-test")
