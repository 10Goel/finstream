"""Validate dedicated persistent storage for AI-SRE alerts."""

from __future__ import annotations

import os
from pathlib import Path


def resolve_alert_inbox_path(
    *,
    environ: dict[str, str] | None = None,
) -> Path:
    """Resolve the configured alert database without creating it."""

    settings = os.environ if environ is None else environ

    inbox_text = settings.get("FINSTREAM_AI_SRE_ALERT_INBOX_DB", "").strip()

    memory_text = settings.get("FINSTREAM_AI_SRE_MEMORY_DB", "").strip()

    if not inbox_text or not memory_text:
        raise ValueError("Both AI-SRE database paths must be configured.")

    inbox = Path(inbox_text)
    memory = Path(memory_text)

    if not inbox.is_absolute() or not memory.is_absolute():
        raise ValueError("AI-SRE database paths must be absolute.")

    inbox = inbox.resolve(strict=False)
    memory = memory.resolve(strict=False)

    if inbox == memory:
        raise ValueError("Alert inbox and historical memory must be separate.")

    if not inbox.parent.is_dir():
        raise ValueError("Alert inbox database directory does not exist.")

    if inbox.exists() and not inbox.is_file():
        raise ValueError("Alert inbox database path is not a file.")

    return inbox
