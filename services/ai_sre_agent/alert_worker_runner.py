"""Explicit, bounded execution of durable alert workers."""

from __future__ import annotations

from services.ai_sre_agent.alert_worker import DurableAlertWorker


def run_bounded_alert_worker(
    worker: DurableAlertWorker,
    *,
    max_items: int = 10,
) -> int:
    """Process no more than max_items pending alerts.

    Execution must be invoked explicitly.
    Failures propagate to the caller.
    No lease recovery, polling, or remediation is started.
    """

    if (
        isinstance(max_items, bool)
        or not isinstance(max_items, int)
        or not 1 <= max_items <= 100
    ):
        raise ValueError("max_items must be an integer between 1 and 100.")

    processed = 0

    for _ in range(max_items):
        if not worker.run_once():
            break

        processed += 1

    return processed
