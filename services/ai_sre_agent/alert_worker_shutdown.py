"""Explicit SIGTERM handling for bounded AI-SRE workers."""

from __future__ import annotations

import signal
import threading
from collections.abc import Iterator
from contextlib import contextmanager


class WorkerTerminationRequested(BaseException):
    """SIGTERM requested termination of the current worker."""


@contextmanager
def sigterm_shutdown_scope() -> Iterator[None]:
    """Handle SIGTERM only inside this explicit execution scope.

    The previous signal handler is restored on exit.

    No background thread, lease recovery, or remediation
    is started by this context manager.
    """
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("SIGTERM handling requires the main thread.")

    def handle_sigterm(
        signum: int,
        frame: object,
    ) -> None:
        del frame

        if signum == signal.SIGTERM:
            raise WorkerTerminationRequested("Worker termination requested.")

    previous_handler = signal.signal(
        signal.SIGTERM,
        handle_sigterm,
    )

    try:
        yield
    finally:
        signal.signal(
            signal.SIGTERM,
            previous_handler,
        )
