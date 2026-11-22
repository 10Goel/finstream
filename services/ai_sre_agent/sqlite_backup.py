"""SQLite-consistent backup and isolated restoration utilities."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from services.ai_sre_agent.sqlite_durability import (
    sync_parent_directory,
)


def verify_integrity(path: Path) -> None:
    """Require a structurally valid SQLite database."""
    path = Path(path)

    if not path.is_file() or path.is_symlink():
        raise ValueError("SQLite database file is missing or unsafe.")

    uri = path.resolve().as_uri() + "?mode=ro"

    with sqlite3.connect(uri, uri=True, timeout=10.0) as connection:
        result = connection.execute("PRAGMA integrity_check").fetchone()

    if result != ("ok",):
        raise RuntimeError("SQLite integrity verification failed.")


def backup_database(source: Path, destination: Path) -> None:
    """Create and atomically publish a verified SQLite backup.

    Never overwrite an existing destination.
    Remove unpublished temporary artifacts on failure.
    """
    import tempfile
    from contextlib import closing

    source = Path(source)
    destination = Path(destination)

    if not source.is_file() or source.is_symlink():
        raise ValueError("Source database is missing or unsafe.")

    if source.resolve() == destination.resolve():
        raise ValueError("Source and destination must differ.")

    if not destination.parent.is_dir():
        raise ValueError("Backup destination directory must exist.")

    verify_integrity(source)

    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{destination.name}.",
        suffix=".tmp",
        dir=destination.parent,
    )

    temporary = Path(temporary_name)

    try:
        os.close(descriptor)

        source_uri = source.resolve().as_uri() + "?mode=ro"

        with (
            closing(
                sqlite3.connect(
                    source_uri,
                    uri=True,
                    timeout=10.0,
                )
            ) as source_connection,
            closing(
                sqlite3.connect(
                    temporary,
                    timeout=10.0,
                )
            ) as destination_connection,
        ):
            source_connection.backup(
                destination_connection,
                pages=100,
                sleep=0.1,
            )

        verify_integrity(temporary)

        with temporary.open("rb") as backup_file:
            os.fsync(backup_file.fileno())

        # A same-directory hard link publishes the completed backup
        # without replacing a destination created by another process.
        os.link(temporary, destination)
        sync_parent_directory(destination)

        # Persist removal of the temporary directory entry.
        temporary.unlink()
        sync_parent_directory(destination)

    finally:
        temporary.unlink(missing_ok=True)


def restore_database(backup: Path, destination: Path) -> None:
    """Restore into a new database, never overwrite an existing one."""
    verify_integrity(backup)
    backup_database(backup, destination)
