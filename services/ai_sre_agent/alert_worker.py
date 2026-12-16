"""Single-claim durable alert worker foundation."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox


class DurableAlertWorker:
    """Process one leased alert through an injected handler.

    No automatic remediation or background execution.
    """

    def __init__(
        self,
        *,
        inbox: SQLiteAlertInbox,
        handler: Callable[[dict[str, Any]], None],
        lease_seconds: float = 300.0,
    ) -> None:
        if not callable(handler):
            raise TypeError("Handler must be callable.")

        if not 0 < lease_seconds <= 3600:
            raise ValueError("Invalid lease duration.")

        self._inbox = inbox
        self._handler = handler
        self._lease_seconds = lease_seconds

    def run_once(self) -> bool:
        """Process at most one pending alert.

        Return False when no alert is available.
        Fail closed when processing is unsuccessful.
        """

        claim = self._inbox.claim_next(
            lease_seconds=self._lease_seconds,
        )

        if claim is None:
            return False

        fingerprint = claim["fingerprint"]
        started_at = claim["started_at"]
        lease_token = claim["lease_token"]

        try:
            self._handler(claim["incident"])
        except Exception:
            acknowledged = self._inbox.fail_claim(
                fingerprint=fingerprint,
                started_at=started_at,
                lease_token=lease_token,
                retryable=False,
            )

            if not acknowledged:
                raise RuntimeError("Alert failure acknowledgement rejected.") from None

            raise

        completed = self._inbox.complete(
            fingerprint=fingerprint,
            started_at=started_at,
            lease_token=lease_token,
        )

        if not completed:
            raise RuntimeError("Alert completion acknowledgement rejected.")

        return True
