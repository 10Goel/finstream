"""Tests for the disabled-by-default archival policy."""

from datetime import datetime, timezone

import pytest

from services.ai_sre_agent.retention import (
    AlertRetentionPolicy,
)


def test_archival_disabled_by_default():
    policy = AlertRetentionPolicy()

    assert policy.may_archive() is False
    assert policy.terminal_retention_days == 30
    assert policy.batch_limit == 100


def test_explicit_enablement():
    policy = AlertRetentionPolicy(enabled=True)

    assert policy.may_archive() is True


def test_utc_cutoff():
    policy = AlertRetentionPolicy(terminal_retention_days=30)

    now = datetime(2026, 11, 7, tzinfo=timezone.utc)

    assert policy.cutoff(now=now) == datetime(2026, 10, 8, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    "days",
    [0, -1, True, 1.5, "30"],
)
def test_invalid_retention_days(days):
    with pytest.raises(ValueError):
        AlertRetentionPolicy(terminal_retention_days=days)


@pytest.mark.parametrize(
    "limit",
    [0, -1, 1001, True, 1.5],
)
def test_invalid_batch_limits(limit):
    with pytest.raises(ValueError):
        AlertRetentionPolicy(batch_limit=limit)


def test_naive_datetime_rejected():
    policy = AlertRetentionPolicy()

    with pytest.raises(ValueError):
        policy.cutoff(
            now=datetime(2026, 11, 7)  # noqa: DTZ001
        )


def test_non_boolean_enablement_rejected():
    with pytest.raises(TypeError):
        AlertRetentionPolicy(enabled=1)
