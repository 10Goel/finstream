"""SIGTERM-aware entrypoint for the bounded AI-SRE alert worker."""

from __future__ import annotations

from services.ai_sre_agent.alert_worker_cli import main as worker_main
from services.ai_sre_agent.alert_worker_shutdown import (
    WorkerTerminationRequested,
    sigterm_shutdown_scope,
)


def main() -> int:
    """Run the existing CLI under explicit SIGTERM protection."""
    try:
        with sigterm_shutdown_scope():
            result = worker_main()

    except WorkerTerminationRequested:
        return 143

    return 0 if result is None else result


if __name__ == "__main__":
    raise SystemExit(main())
