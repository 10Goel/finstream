"""Explicit, bounded AI-SRE archival execution."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.retention import AlertRetentionPolicy


class RetentionExecutionDenied(RuntimeError):
    """Archival execution was not explicitly authorized."""


@dataclass(frozen=True)
class RetentionResult:
    """Result of a single controlled archival invocation."""

    dry_run: bool
    cutoff: datetime
    batch_limit: int
    archived_count: int | None


def execute_retention(
    *,
    inbox: SQLiteAlertInbox,
    policy: AlertRetentionPolicy,
    now: datetime,
    dry_run: bool = True,
    confirmed: bool = False,
) -> RetentionResult:
    """Perform at most one explicitly authorized archive batch.

    Dry-run calculates policy parameters only. It does
    not inspect, mutate, or count database records.

    This function is not a scheduler or public endpoint.
    """
    if type(dry_run) is not bool:
        raise TypeError("dry_run must be boolean.")

    if type(confirmed) is not bool:
        raise TypeError("confirmed must be boolean.")

    cutoff = policy.cutoff(now=now)

    if dry_run:
        return RetentionResult(
            dry_run=True,
            cutoff=cutoff,
            batch_limit=policy.batch_limit,
            archived_count=None,
        )

    if not policy.may_archive():
        raise RetentionExecutionDenied("Retention policy is disabled.")

    if not confirmed:
        raise RetentionExecutionDenied("Explicit archival confirmation required.")

    count = inbox.archive_terminal(
        before=cutoff,
        limit=policy.batch_limit,
    )

    return RetentionResult(
        dry_run=False,
        cutoff=cutoff,
        batch_limit=policy.batch_limit,
        archived_count=count,
    )
