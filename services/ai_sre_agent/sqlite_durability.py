"""Linux filesystem durability helpers for SQLite backups."""

from __future__ import annotations

import os
from pathlib import Path


def sync_parent_directory(path: Path) -> None:
    """Synchronize directory metadata after backup publication.

    Intended for Linux filesystems that support directory fsync.
    Errors propagate to the caller rather than being suppressed.
    """
    directory = Path(path).parent

    flags = os.O_RDONLY | os.O_DIRECTORY
    flags |= getattr(os, "O_CLOEXEC", 0)

    descriptor = os.open(directory, flags)

    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
