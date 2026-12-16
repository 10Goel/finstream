"""Explicit, non-background lifecycle for a durable alert worker."""

from __future__ import annotations

import threading

from services.ai_sre_agent.alert_worker import DurableAlertWorker


class ControlledAlertWorker:
    """Run bounded work without automatic startup or polling.

    Coordinates runs within one process only.
    Shutdown takes effect between individual claims.
    """

    def __init__(self, *, worker: DurableAlertWorker) -> None:
        if not isinstance(worker, DurableAlertWorker):
            raise TypeError("A DurableAlertWorker is required.")

        self._worker = worker
        self._run_lock = threading.Lock()
        self._shutdown = threading.Event()

    def run(self, *, max_items: int = 1) -> int:
        """Process up to max_items when explicitly invoked."""

        if (
            isinstance(max_items, bool)
            or not isinstance(max_items, int)
            or not 1 <= max_items <= 100
        ):
            raise ValueError("max_items must be an integer between 1 and 100.")

        if not self._run_lock.acquire(blocking=False):
            raise RuntimeError("Alert worker is already running.")

        try:
            if self._shutdown.is_set():
                raise RuntimeError("Alert worker has been shut down.")

            processed = 0

            for _ in range(max_items):
                if self._shutdown.is_set():
                    break

                if not self._worker.run_once():
                    break

                processed += 1

            return processed
        finally:
            self._run_lock.release()

    def shutdown(self) -> None:
        """Prevent new claims; do not interrupt an active claim."""
        self._shutdown.set()

    @property
    def is_shutdown(self) -> bool:
        return self._shutdown.is_set()
