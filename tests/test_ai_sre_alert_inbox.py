"""Durable AI-SRE alert inbox regression tests."""

import pytest

from services.ai_sre_agent.alert_inbox import (
    AlertInboxFullError,
    SQLiteAlertInbox,
)
from services.ai_sre_agent.alert_normalization import (
    normalize_alertmanager_alert,
)
from tests.test_ai_sre_alert_normalization import (
    make_alert,
)


def incident(fingerprint="first-alert"):
    alert = make_alert()
    alert["fingerprint"] = fingerprint
    return normalize_alertmanager_alert(alert)


def test_persists_across_store_recreation(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    first = SQLiteAlertInbox(path)

    assert first.enqueue((incident(),)) == 1

    second = SQLiteAlertInbox(path)
    assert second.pending_count() == 1


def test_duplicate_is_idempotent(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "inbox.sqlite3")
    item = incident()

    assert inbox.enqueue((item,)) == 1
    assert inbox.enqueue((item,)) == 0
    assert inbox.pending_count() == 1


def test_capacity_failure_is_atomic(tmp_path):
    inbox = SQLiteAlertInbox(
        tmp_path / "inbox.sqlite3",
        max_pending=1,
    )

    with pytest.raises(AlertInboxFullError):
        inbox.enqueue(
            (
                incident("first"),
                incident("second"),
            )
        )

    assert inbox.pending_count() == 0


def test_duplicate_in_batch_is_inserted_once(tmp_path):
    inbox = SQLiteAlertInbox(tmp_path / "inbox.sqlite3")
    item = incident()

    assert inbox.enqueue((item, item)) == 1
    assert inbox.pending_count() == 1


def test_concurrent_duplicate_writers(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / "inbox.sqlite3"
    SQLiteAlertInbox(path)
    item = incident("concurrent-alert")
    barrier = Barrier(8)

    def submit(_):
        store = SQLiteAlertInbox(path)
        barrier.wait(timeout=10)
        return store.enqueue((item,))

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(submit, range(8)))

    assert sum(results) == 1
    assert SQLiteAlertInbox(path).pending_count() == 1


def test_concurrent_capacity_is_enforced(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / "inbox.sqlite3"
    SQLiteAlertInbox(path, max_pending=1)
    barrier = Barrier(2)

    def submit(fingerprint):
        store = SQLiteAlertInbox(path, max_pending=1)
        barrier.wait(timeout=10)
        try:
            return store.enqueue((incident(fingerprint),))
        except AlertInboxFullError:
            return 0

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                submit,
                ("concurrent-first", "concurrent-second"),
            )
        )

    assert sum(results) == 1
    assert SQLiteAlertInbox(path).pending_count() == 1


def test_rejected_batch_preserves_existing_alert(tmp_path):
    path = tmp_path / "inbox.sqlite3"
    inbox = SQLiteAlertInbox(path, max_pending=2)

    original = incident("existing-alert")
    assert inbox.enqueue((original,)) == 1

    with pytest.raises(AlertInboxFullError):
        inbox.enqueue(
            (
                incident("new-first"),
                incident("new-second"),
            )
        )

    assert inbox.pending_count() == 1

    # Existing alert remains idempotent after rejection.
    restarted = SQLiteAlertInbox(path, max_pending=2)
    assert restarted.enqueue((original,)) == 0

    # The available slot was not partially consumed.
    assert restarted.enqueue((incident("new-second"),)) == 1

    assert restarted.pending_count() == 2
