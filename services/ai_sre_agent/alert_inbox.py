"""Durable, idempotent inbox for validated AI-SRE alerts."""

from __future__ import annotations

import json
import math
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from services.ai_sre_agent.models import (
    AlertStatus,
    Incident,
)


class AlertInboxFullError(RuntimeError):
    """The durable pending-alert capacity is exhausted."""


class SQLiteAlertInbox:
    """Persist validated firing incidents without executing them."""

    def __init__(
        self,
        path: str | Path,
        *,
        max_pending: int = 128,
    ) -> None:
        if max_pending < 1:
            raise ValueError("max_pending must be positive.")

        self.path = Path(path)
        self.max_pending = max_pending

        if not self.path.is_absolute():
            raise ValueError("Inbox path must be absolute.")

        if not self.path.parent.is_dir():
            raise ValueError("Inbox directory does not exist.")

        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS alert_inbox (
                    fingerprint TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    incident_json TEXT NOT NULL,
                    state TEXT NOT NULL
                        CHECK (state IN ('pending')),
                    created_at TEXT NOT NULL
                        DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (fingerprint, started_at)
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS alert_delivery (
                    fingerprint TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    state TEXT NOT NULL DEFAULT 'pending'
                        CHECK (state IN (
                            'pending',
                            'processing',
                            'completed',
                            'failed'
                        )),
                    attempts INTEGER NOT NULL DEFAULT 0
                        CHECK (attempts >= 0),
                    lease_token TEXT,
                    lease_until REAL,
                    updated_at TEXT NOT NULL
                        DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (fingerprint, started_at)
                )
            """)

            connection.execute("""
                INSERT OR IGNORE INTO alert_delivery (
                    fingerprint, started_at
                )
                SELECT fingerprint, started_at
                FROM alert_inbox
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS alert_identity (
                    fingerprint TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL
                        DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (fingerprint, started_at)
                )
            """)

            connection.execute("""
                INSERT OR IGNORE INTO alert_identity (
                    fingerprint, started_at
                )
                SELECT fingerprint, started_at
                FROM alert_inbox
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS alert_archive (
                    fingerprint TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    incident_json TEXT NOT NULL,
                    delivery_state TEXT NOT NULL
                        CHECK (delivery_state IN ('completed', 'failed')),
                    delivery_updated_at TEXT NOT NULL,
                    archived_at TEXT NOT NULL
                        DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (fingerprint, started_at)
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.path,
            timeout=10.0,
        )
        connection.execute("PRAGMA busy_timeout=10000")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def enqueue(
        self,
        incidents: tuple[Incident, ...],
    ) -> int:
        """Atomically persist unique firing incidents.

        Return the number newly inserted.
        Existing incidents remain unchanged.
        """
        if not isinstance(incidents, tuple):
            raise TypeError("Incidents must be a tuple.")

        if any(not isinstance(item, Incident) for item in incidents):
            raise TypeError("Invalid incident.")

        if any(item.alert_status is not AlertStatus.FIRING for item in incidents):
            raise ValueError("Only firing alerts can be queued.")

        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")

            existing = connection.execute("""
                SELECT COUNT(*)
                FROM alert_delivery
                WHERE state IN ('pending', 'processing')
            """).fetchone()[0]

            unique = {
                (
                    item.fingerprint,
                    item.started_at.isoformat(),
                ): item
                for item in incidents
            }

            new_items = []

            for key, item in unique.items():
                found = connection.execute(
                    """
                    SELECT 1 FROM alert_identity
                    WHERE fingerprint = ?
                      AND started_at = ?
                    """,
                    key,
                ).fetchone()

                if found is None:
                    new_items.append((key, item))

            if existing + len(new_items) > self.max_pending:
                raise AlertInboxFullError("Durable alert inbox capacity exhausted.")

            for (fingerprint, started_at), item in new_items:
                document = {
                    "incident_id": item.incident_id,
                    "fingerprint": fingerprint,
                    "alert_name": item.alert_name,
                    "alert_status": item.alert_status.value,
                    "severity": item.severity,
                    "affected_service": item.affected_service,
                    "instance": item.instance,
                    "summary": item.summary,
                    "started_at": started_at,
                    "resolved_at": (
                        item.resolved_at.isoformat()
                        if item.resolved_at is not None
                        else None
                    ),
                }

                connection.execute(
                    """
                    INSERT INTO alert_inbox (
                        fingerprint,
                        started_at,
                        incident_json,
                        state
                    )
                    VALUES (?, ?, ?, 'pending')
                    """,
                    (
                        fingerprint,
                        started_at,
                        json.dumps(document),
                    ),
                )

            connection.execute("""
                INSERT OR IGNORE INTO alert_delivery (
                    fingerprint, started_at
                )
                SELECT fingerprint, started_at
                FROM alert_inbox
            """)

            connection.execute("""
                INSERT OR IGNORE INTO alert_identity (
                    fingerprint, started_at
                )
                SELECT fingerprint, started_at
                FROM alert_inbox
            """)

            connection.commit()
            return len(new_items)

        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def claim_next(
        self,
        *,
        lease_seconds: float = 300.0,
    ) -> dict | None:
        """Atomically claim one pending alert."""
        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, (int, float))
            or not math.isfinite(lease_seconds)
            or not 0 < lease_seconds <= 3600
        ):
            raise ValueError("Invalid lease duration.")

        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")

            row = connection.execute("""
                SELECT
                    d.fingerprint,
                    d.started_at,
                    i.incident_json
                FROM alert_delivery AS d
                JOIN alert_inbox AS i
                  ON i.fingerprint = d.fingerprint
                 AND i.started_at = d.started_at
                WHERE d.state = 'pending'
                ORDER BY
                    i.created_at,
                    d.fingerprint,
                    d.started_at
                LIMIT 1
            """).fetchone()

            if row is None:
                connection.commit()
                return None

            fingerprint, started_at, document = row
            token = uuid.uuid4().hex
            lease_until = time.time() + lease_seconds

            cursor = connection.execute(
                """
                UPDATE alert_delivery
                SET state = 'processing',
                    attempts = attempts + 1,
                    lease_token = ?,
                    lease_until = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE fingerprint = ?
                  AND started_at = ?
                  AND state = 'pending'
            """,
                (
                    token,
                    lease_until,
                    fingerprint,
                    started_at,
                ),
            )

            if cursor.rowcount != 1:
                raise RuntimeError("Atomic alert claim failed.")

            connection.commit()

            return {
                "fingerprint": fingerprint,
                "started_at": started_at,
                "incident": json.loads(document),
                "lease_token": token,
                "lease_until": lease_until,
            }

        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def fail_claim(
        self,
        *,
        fingerprint: str,
        started_at: str,
        lease_token: str,
        retryable: bool = False,
        max_attempts: int = 3,
    ) -> bool:
        """Acknowledge failure of a currently leased alert.

        Retry only when explicitly requested and attempts
        remain. Never perform an external side effect.
        """
        if not isinstance(lease_token, str) or not lease_token:
            raise ValueError("Lease token is required.")

        if not isinstance(retryable, bool):
            raise TypeError("retryable must be boolean.")

        if (
            isinstance(max_attempts, bool)
            or not isinstance(max_attempts, int)
            or max_attempts < 1
        ):
            raise ValueError("max_attempts must be a positive integer.")

        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")

            now = time.time()

            cursor = connection.execute(
                """
                UPDATE alert_delivery
                SET state = CASE
                        WHEN ? = 1 AND attempts < ?
                        THEN 'pending'
                        ELSE 'failed'
                    END,
                    lease_token = NULL,
                    lease_until = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE fingerprint = ?
                  AND started_at = ?
                  AND state = 'processing'
                  AND lease_token = ?
                  AND lease_until > ?
            """,
                (
                    int(retryable),
                    max_attempts,
                    fingerprint,
                    started_at,
                    lease_token,
                    now,
                ),
            )

            connection.commit()
            return cursor.rowcount == 1

        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def recover_expired(
        self,
        *,
        max_attempts: int = 3,
    ) -> tuple[int, int]:
        """Recover expired claims or mark exhausted ones failed.

        Returns (retried, failed). This operation does not
        execute investigations or authorize remediation.
        """
        if (
            isinstance(max_attempts, bool)
            or not isinstance(max_attempts, int)
            or max_attempts < 1
        ):
            raise ValueError("max_attempts must be a positive integer.")

        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")
            now = time.time()

            failed = connection.execute(
                """
                UPDATE alert_delivery
                SET state = 'failed',
                    lease_token = NULL,
                    lease_until = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE state = 'processing'
                  AND lease_until <= ?
                  AND attempts >= ?
            """,
                (
                    now,
                    max_attempts,
                ),
            ).rowcount

            retried = connection.execute(
                """
                UPDATE alert_delivery
                SET state = 'pending',
                    lease_token = NULL,
                    lease_until = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE state = 'processing'
                  AND lease_until <= ?
                  AND attempts < ?
            """,
                (
                    now,
                    max_attempts,
                ),
            ).rowcount

            connection.commit()
            return retried, failed

        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def renew_lease(
        self,
        *,
        fingerprint: str,
        started_at: str,
        lease_token: str,
        lease_seconds: float = 300.0,
    ) -> bool:
        """Extend an active claim without changing its ownership.

        Expired, completed, failed, and stale-token claims
        cannot be renewed. No investigation is started.
        """
        import math

        if not isinstance(lease_token, str) or not lease_token:
            raise ValueError("Lease token is required.")

        if (
            isinstance(lease_seconds, bool)
            or not isinstance(lease_seconds, (int, float))
            or not math.isfinite(lease_seconds)
            or not 0 < lease_seconds <= 3600
        ):
            raise ValueError("Invalid lease duration.")

        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")
            now = time.time()

            cursor = connection.execute(
                """
                UPDATE alert_delivery
                SET lease_until = MAX(lease_until, ?),
                    updated_at = CURRENT_TIMESTAMP
                WHERE fingerprint = ?
                  AND started_at = ?
                  AND state = 'processing'
                  AND lease_token = ?
                  AND lease_until > ?
                """,
                (
                    now + lease_seconds,
                    fingerprint,
                    started_at,
                    lease_token,
                    now,
                ),
            )

            connection.commit()
            return cursor.rowcount == 1

        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def complete(
        self,
        *,
        fingerprint: str,
        started_at: str,
        lease_token: str,
    ) -> bool:
        """Complete only a currently valid leased claim."""
        if not lease_token:
            raise ValueError("Lease token is required.")

        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")

            cursor = connection.execute(
                """
                UPDATE alert_delivery
                SET state = 'completed',
                    lease_token = NULL,
                    lease_until = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE fingerprint = ?
                  AND started_at = ?
                  AND state = 'processing'
                  AND lease_token = ?
                  AND lease_until > ?
            """,
                (
                    fingerprint,
                    started_at,
                    lease_token,
                    time.time(),
                ),
            )

            connection.commit()
            return cursor.rowcount == 1

        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def archive_terminal(
        self,
        *,
        before: datetime,
        limit: int = 100,
    ) -> int:
        """Atomically archive old terminal alerts only.

        Preserve permanent deduplication identities.
        No cleanup runs automatically.
        """
        if (
            not isinstance(before, datetime)
            or before.tzinfo is None
            or before.utcoffset() is None
        ):
            raise ValueError("An aware UTC-compatible cutoff is required.")

        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Archive limit must be a positive integer.")

        cutoff = before.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

        connection = self._connect()

        try:
            connection.execute("BEGIN IMMEDIATE")

            rows = connection.execute(
                """
                SELECT
                    i.fingerprint,
                    i.started_at,
                    i.incident_json,
                    d.state,
                    d.updated_at
                FROM alert_delivery AS d
                JOIN alert_inbox AS i
                  ON i.fingerprint = d.fingerprint
                 AND i.started_at = d.started_at
                JOIN alert_identity AS x
                  ON x.fingerprint = d.fingerprint
                 AND x.started_at = d.started_at
                WHERE d.state IN ('completed', 'failed')
                  AND d.updated_at < ?
                ORDER BY d.updated_at, d.fingerprint, d.started_at
                LIMIT ?
            """,
                (cutoff, limit),
            ).fetchall()

            if not rows:
                connection.commit()
                return 0

            connection.executemany(
                """
                INSERT INTO alert_archive (
                    fingerprint,
                    started_at,
                    incident_json,
                    delivery_state,
                    delivery_updated_at
                )
                VALUES (?, ?, ?, ?, ?)
            """,
                rows,
            )

            keys = [(row[0], row[1]) for row in rows]

            deleted_delivery = connection.executemany(
                """
                DELETE FROM alert_delivery
                WHERE fingerprint = ?
                  AND started_at = ?
                  AND state IN ('completed', 'failed')
            """,
                keys,
            ).rowcount

            if deleted_delivery != len(rows):
                raise RuntimeError("Archive delivery consistency check failed.")

            deleted_inbox = connection.executemany(
                """
                DELETE FROM alert_inbox
                WHERE fingerprint = ?
                  AND started_at = ?
            """,
                keys,
            ).rowcount

            if deleted_inbox != len(rows):
                raise RuntimeError("Archive inbox consistency check failed.")

            connection.commit()
            return len(rows)

        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def delivery_state_counts(self) -> dict[str, int]:
        """Count delivery states without modifying incident data."""
        counts = {
            "pending": 0,
            "processing": 0,
            "completed": 0,
            "failed": 0,
        }

        with self._connect() as connection:
            rows = connection.execute("""
                SELECT state, COUNT(*)
                FROM alert_delivery
                GROUP BY state
            """).fetchall()

        for state, count in rows:
            counts[state] = count

        return counts

    def active_count(self) -> int:
        """Count pending and processing deliveries only."""
        with self._connect() as connection:
            row = connection.execute("""
                SELECT COUNT(*)
                FROM alert_delivery
                WHERE state IN ('pending', 'processing')
            """).fetchone()

        return int(row[0])

    def pending_count(self) -> int:
        """Return the durable pending-record count."""
        with self._connect() as connection:
            return connection.execute("SELECT COUNT(*) FROM alert_inbox").fetchone()[0]
