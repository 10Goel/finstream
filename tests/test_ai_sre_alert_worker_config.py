"""Tests for fail-closed durable worker configuration."""

from __future__ import annotations

import pytest

from services.ai_sre_agent.alert_worker_config import (
    AlertWorkerSettings,
    load_alert_worker_settings,
)


def test_default_settings():
    settings = load_alert_worker_settings({})

    assert settings.max_items == 10
    assert settings.lease_seconds == 300.0
    assert settings.investigation_timeout_seconds == 180.0


def test_explicit_settings():
    settings = load_alert_worker_settings(
        {
            "FINSTREAM_AI_SRE_WORKER_MAX_ITEMS": "5",
            "FINSTREAM_AI_SRE_WORKER_LEASE_SECONDS": "120",
            "FINSTREAM_AI_SRE_INVESTIGATION_TIMEOUT_SECONDS": "60",
        }
    )

    assert settings.max_items == 5
    assert settings.lease_seconds == 120.0
    assert settings.investigation_timeout_seconds == 60.0


def test_maximum_limits_accepted():
    settings = AlertWorkerSettings(
        max_items=100,
        lease_seconds=3600.0,
        investigation_timeout_seconds=3600.0,
    )

    assert settings.max_items == 100


@pytest.mark.parametrize(
    "value",
    ["0", "-1", "101", "1.5", "invalid", "", "True"],
)
def test_invalid_batch_size_rejected(value):
    with pytest.raises(ValueError):
        load_alert_worker_settings({"FINSTREAM_AI_SRE_WORKER_MAX_ITEMS": value})


@pytest.mark.parametrize(
    "name",
    [
        "FINSTREAM_AI_SRE_WORKER_LEASE_SECONDS",
        "FINSTREAM_AI_SRE_INVESTIGATION_TIMEOUT_SECONDS",
    ],
)
@pytest.mark.parametrize(
    "value",
    ["0", "-1", "3601", "nan", "inf", "-inf", "", "invalid"],
)
def test_invalid_durations_rejected(name, value):
    with pytest.raises(ValueError):
        load_alert_worker_settings({name: value})


def test_boolean_batch_size_rejected():
    with pytest.raises(ValueError):
        AlertWorkerSettings(max_items=True)


def test_boolean_duration_rejected():
    with pytest.raises(ValueError):
        AlertWorkerSettings(lease_seconds=True)


def test_settings_are_immutable():
    settings = AlertWorkerSettings()

    with pytest.raises(AttributeError):
        settings.max_items = 50


def test_unrelated_environment_values_ignored():
    settings = load_alert_worker_settings({"UNRELATED_SETTING": "anything"})

    assert settings == AlertWorkerSettings()


def test_invalid_explicit_environment_fails_closed():
    with pytest.raises(ValueError):
        load_alert_worker_settings({"FINSTREAM_AI_SRE_WORKER_MAX_ITEMS": "1000"})
