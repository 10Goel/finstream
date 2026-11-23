"""Explicit, disabled-by-default AI-SRE archival policy."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone


@dataclass(frozen=True)
class AlertRetentionPolicy:
    """Calculate safe archival eligibility without executing it."""

    enabled: bool = False
    terminal_retention_days: int = 30
    batch_limit: int = 100

    def __post_init__(self) -> None:
        if type(self.enabled) is not bool:
            raise TypeError("enabled must be a boolean.")

        if (
            type(self.terminal_retention_days) is not int
            or self.terminal_retention_days < 1
        ):
            raise ValueError("terminal_retention_days must be a positive integer.")

        if type(self.batch_limit) is not int or not 1 <= self.batch_limit <= 1000:
            raise ValueError("batch_limit must be between 1 and 1000.")

    def cutoff(self, *, now: datetime) -> datetime:
        """Return an aware UTC cutoff for terminal records."""
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("now must be timezone-aware.")

        return now.astimezone(timezone.utc) - timedelta(
            days=self.terminal_retention_days
        )

    def may_archive(self) -> bool:
        """Return whether archival is explicitly enabled."""
        return self.enabled
