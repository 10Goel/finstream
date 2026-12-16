"""Fail-closed authorization gate for the dedicated AI-SRE worker."""

from __future__ import annotations

import subprocess
from pathlib import Path

KUBECTL = str(Path.home() / ".local/bin/kubectl-1.34")
NAMESPACE = "finstream"

IDENTITY = "system:serviceaccount:finstream:ai-sre-worker"

REQUIRED = (
    ("list", "pods", None),
    ("get", "pods", "log"),
    ("list", "events", None),
    ("get", "deployments.apps", None),
)

FORBIDDEN = (
    ("get", "secrets", None),
    ("list", "secrets", None),
    ("create", "pods", None),
    ("delete", "pods", None),
    ("patch", "deployments.apps", None),
    ("update", "deployments.apps", None),
    ("create", "jobs.batch", None),
    ("delete", "jobs.batch", None),
    ("create", "rolebindings.rbac.authorization.k8s.io", None),
)


def can_i(
    verb: str,
    resource: str,
    subresource: str | None = None,
) -> bool:
    """Query an effective permission without mutating the cluster."""

    command = [
        KUBECTL,
        "auth",
        "can-i",
        verb,
        resource,
        f"--as={IDENTITY}",
        f"--namespace={NAMESPACE}",
    ]

    if subresource is not None:
        command.append(f"--subresource={subresource}")

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )

    answer = result.stdout.strip()

    if result.returncode not in (0, 1):
        raise RuntimeError(f"Authorization command failed: {result.stderr}")

    if answer not in ("yes", "no"):
        raise RuntimeError(f"Unexpected authorization response: {answer!r}")

    return answer == "yes"


def main() -> int:
    """Reject missing privileges and excessive privileges."""

    failures = []

    print("=== REQUIRED WORKER PERMISSIONS ===")

    for verb, resource, subresource in REQUIRED:
        allowed = can_i(verb, resource, subresource)

        target = f"{resource}/{subresource}" if subresource else resource

        print(f"{verb} {target}: {allowed}")

        if not allowed:
            failures.append(f"Missing: {verb} {target}")

    print("\n=== FORBIDDEN WORKER PERMISSIONS ===")

    for verb, resource, subresource in FORBIDDEN:
        allowed = can_i(verb, resource, subresource)

        target = f"{resource}/{subresource}" if subresource else resource

        print(f"{verb} {target}: {allowed}")

        if allowed:
            failures.append(f"Excessive: {verb} {target}")

    if failures:
        print("\nFAIL: Worker authorization rejected.")

        for failure in failures:
            print(f"- {failure}")

        return 1

    print("\nPASS: Dedicated worker RBAC verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
