"""Deterministic admission-gate tests."""

import pytest

from services.ai_sre_agent.alert_admission import (
    AdmissionCapacityError,
    AlertAdmissionGate,
)
from tests.test_ai_sre_alert_normalization import (
    make_alert,
)


def envelope(*alerts):
    return {
        "version": "4",
        "status": "firing",
        "alerts": list(alerts),
    }


def test_valid_firing_alert_is_admitted():
    gate = AlertAdmissionGate()

    result = gate.admit(envelope(make_alert()))

    assert len(result) == 1
    assert result[0].affected_service == "processor"


def test_duplicate_alert_is_not_readmitted():
    gate = AlertAdmissionGate()
    payload = envelope(make_alert())

    assert len(gate.admit(payload)) == 1
    assert gate.admit(payload) == ()


def test_duplicate_within_batch_is_admitted_once():
    gate = AlertAdmissionGate()
    alert = make_alert()

    result = gate.admit(envelope(alert, alert))

    assert len(result) == 1


def test_resolved_alert_is_not_executed():
    gate = AlertAdmissionGate()

    result = gate.admit(envelope(make_alert(status="resolved")))

    assert result == ()


def test_unsupported_service_is_ignored():
    gate = AlertAdmissionGate()

    result = gate.admit(envelope(make_alert(job="finstream-ai-sre")))

    assert result == ()


def test_invalid_batch_does_not_change_state():
    gate = AlertAdmissionGate()
    valid = make_alert()
    invalid = make_alert()
    invalid["fingerprint"] = ""

    with pytest.raises(ValueError):
        gate.admit(envelope(valid, invalid))

    assert len(gate.admit(envelope(valid))) == 1


def test_oversized_batch_is_rejected():
    gate = AlertAdmissionGate(max_alerts=1)

    with pytest.raises(AdmissionCapacityError):
        gate.admit(envelope(make_alert(), make_alert()))


def test_capacity_exhaustion_is_explicit():
    gate = AlertAdmissionGate(max_seen=1)

    first = make_alert()
    second = make_alert()
    second["fingerprint"] = "different-fingerprint"

    assert len(gate.admit(envelope(first))) == 1

    with pytest.raises(AdmissionCapacityError):
        gate.admit(envelope(second))


def test_expired_entry_can_be_admitted_again():
    current_time = [100.0]

    gate = AlertAdmissionGate(
        ttl_seconds=10,
        clock=lambda: current_time[0],
    )
    payload = envelope(make_alert())

    assert len(gate.admit(payload)) == 1

    current_time[0] = 105.0
    assert gate.admit(payload) == ()

    current_time[0] = 111.0
    assert len(gate.admit(payload)) == 1


def test_unsupported_version_is_rejected():
    gate = AlertAdmissionGate()

    with pytest.raises(ValueError):
        gate.admit(
            {
                "version": "unknown",
                "alerts": [],
            }
        )


def test_concurrent_duplicate_admission_only_once():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    gate = AlertAdmissionGate()
    payload = envelope(make_alert())
    barrier = Barrier(8)

    def submit():
        barrier.wait(timeout=10)
        return gate.admit(payload)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: submit(), range(8)))

    assert sum(len(result) for result in results) == 1


def test_capacity_rejection_does_not_partially_commit():
    gate = AlertAdmissionGate(max_seen=2)

    first = make_alert()
    second = make_alert()
    third = make_alert()

    second["fingerprint"] = "second-alert"
    third["fingerprint"] = "third-alert"

    assert len(gate.admit(envelope(first))) == 1

    with pytest.raises(AdmissionCapacityError):
        gate.admit(envelope(second, third))

    # Neither new alert should have been committed.
    # One free slot must remain available.
    assert len(gate.admit(envelope(third))) == 1

    # The failed batch must not have marked
    # the other alert as already admitted.
    with pytest.raises(AdmissionCapacityError):
        gate.admit(envelope(second))
