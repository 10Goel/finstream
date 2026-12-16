"""Explicit command-line entrypoint for the durable AI-SRE worker."""

from __future__ import annotations

import argparse
import math
import sys
from collections.abc import Sequence

from services.ai_sre_agent.alert_worker_runner import (
    run_bounded_alert_worker,
)
from services.ai_sre_agent.alert_worker_runtime import (
    create_runtime_alert_worker,
)
from services.ai_sre_agent.production import create_production_runtime


def bounded_items(value: str) -> int:
    """Validate the maximum number of alerts per invocation."""
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("max-items must be an integer.") from exc

    if not 1 <= parsed <= 100:
        raise argparse.ArgumentTypeError("max-items must be between 1 and 100.")

    return parsed


def bounded_duration(value: str) -> float:
    """Validate a positive, finite, bounded duration."""
    try:
        parsed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Duration must be numeric.") from exc

    if not math.isfinite(parsed) or not 0 < parsed <= 3600:
        raise argparse.ArgumentTypeError(
            "Duration must be finite and between 0 and 3600 seconds."
        )

    return parsed


def bounded_lease(value: str) -> float:
    """Validate the worker lease duration."""
    return bounded_duration(value)


def main(argv: Sequence[str] | None = None) -> int:
    """Execute one explicitly requested, bounded worker session."""
    parser = argparse.ArgumentParser(
        description="Run the guarded FinStream AI-SRE alert worker.",
    )

    parser.add_argument(
        "--max-items",
        type=bounded_items,
        default=1,
        help="Maximum alerts to process (default: 1).",
    )

    parser.add_argument(
        "--lease-seconds",
        type=bounded_lease,
        default=300.0,
        help="Claim lease duration (default: 300 seconds).",
    )

    parser.add_argument(
        "--investigation-timeout-seconds",
        type=bounded_duration,
        default=180.0,
        help="Investigation deadline (default: 180 seconds).",
    )

    args = parser.parse_args(argv)

    if args.investigation_timeout_seconds >= args.lease_seconds:
        parser.error("Investigation timeout must be shorter than the alert lease.")

    components = create_production_runtime()

    worker = create_runtime_alert_worker(
        components,
        lease_seconds=args.lease_seconds,
        investigation_timeout_seconds=(args.investigation_timeout_seconds),
    )

    try:
        processed = run_bounded_alert_worker(
            worker,
            max_items=args.max_items,
        )
    except KeyboardInterrupt:
        print(
            "Worker interrupted; in-flight claim was not acknowledged by the CLI.",
            file=sys.stderr,
        )
        return 130

    print(f"Processed {processed} alert(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
