"""SQLite write-lock contention and claim failure safety."""

from __future__ import annotations

import sqlite3
from concurrent.futures import (
    ThreadPoolExecutor,
)
from concurrent.futures import (
    TimeoutError as FutureTimeoutError,
)
from datetime import datetime, timezone
from threading import Event

import pytest

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.models import AlertStatus, Incident


def make_incident() -> Incident:
    return Incident(
        fingerprint="sqlite-lock-safety",
        alert_name="FinStreamHighAPILatency",
        alert_status=AlertStatus.FIRING,
        severity="warning",
        affected_service="api",
        instance="sqlite-lock-test",
        summary="SQLite transaction locking test",
        started_at=datetime(
            2026,
            11,
            10,
            tzinfo=timezone.utc,
        ),
        resolved_at=None,
    )


def prepare_inbox(tmp_path):
    path = tmp_path / "locking.sqlite3"

    inbox = SQLiteAlertInbox(path)
    incident = make_incident()

    assert inbox.enqueue((incident,)) == 1

    return path, inbox, incident


def test_claim_waits_for_write_lock_then_succeeds(tmp_path):
    path, inbox, incident = prepare_inbox(tmp_path)

    locker = sqlite3.connect(path, timeout=1.0)
    started = Event()

    try:
        # Hold a SQLite write lock before the worker starts.
        locker.execute("BEGIN IMMEDIATE")

        def attempt_claim():
            started.set()

            return inbox.claim_next(
                lease_seconds=300.0,
            )

        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(attempt_claim)

            try:
                assert started.wait(timeout=5.0)

                # The worker cannot acquire the write lock
                # while the other transaction holds it.
                with pytest.raises(FutureTimeoutError):
                    future.result(timeout=0.2)

            finally:
                # Always release the lock, including on
                # assertion failures.
                locker.rollback()

            claim = future.result(timeout=15.0)

        assert claim is not None
        assert claim["fingerprint"] == incident.fingerprint

        assert inbox.complete(
            fingerprint=claim["fingerprint"],
            started_at=claim["started_at"],
            lease_token=claim["lease_token"],
        )

    finally:
        locker.close()

    reopened = SQLiteAlertInbox(path)

    assert reopened.claim_next() is None


def test_locked_claim_failure_preserves_pending_incident(
    tmp_path,
    monkeypatch,
):
    path, inbox, incident = prepare_inbox(tmp_path)

    original_connect = inbox._connect

    def short_timeout_connect():
        connection = original_connect()

        # Override the default SQLite busy timeout only
        # for this test's inbox connection.
        connection.execute("PRAGMA busy_timeout=100")

        return connection

    monkeypatch.setattr(
        inbox,
        "_connect",
        short_timeout_connect,
    )

    locker = sqlite3.connect(path, timeout=1.0)

    try:
        locker.execute("BEGIN IMMEDIATE")

        # The claim must fail rather than proceed without
        # acquiring the SQLite transaction lock.
        with pytest.raises(
            sqlite3.OperationalError,
            match="locked",
        ):
            inbox.claim_next(
                lease_seconds=300.0,
            )

    finally:
        locker.rollback()
        locker.close()

    # Use a fresh inbox instance to verify that failure
    # did not consume or corrupt the pending incident.
    reopened = SQLiteAlertInbox(path)

    claim = reopened.claim_next(
        lease_seconds=300.0,
    )

    assert claim is not None
    assert claim["fingerprint"] == incident.fingerprint

    assert reopened.complete(
        fingerprint=claim["fingerprint"],
        started_at=claim["started_at"],
        lease_token=claim["lease_token"],
    )

    assert reopened.claim_next() is None
