"""Read-only RBAC audit for the FinStream AI-SRE worker."""

from __future__ import annotations

import os
import subprocess
import sys

KUBECTL = os.path.expanduser("~/.local/bin/kubectl-1.34")

NAMESPACE = "finstream"
WORKER_JOB = "ai-sre-alert-worker-manual"
API_DEPLOYMENT = "ai-sre-agent"


def kubectl(*args: str) -> str:
    result = subprocess.run(
        [KUBECTL, *args],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )

    return result.stdout.strip()


def service_account(kind: str, name: str) -> str:
    if kind == "job":
        path = "{.spec.template.spec.serviceAccountName}"
    else:
        path = "{.spec.template.spec.serviceAccountName}"

    return kubectl(
        "-n",
        NAMESPACE,
        "get",
        kind,
        name,
        "-o",
        f"jsonpath={path}",
    )


def allowed(
    identity: str,
    verb: str,
    resource: str,
) -> bool:
    result = kubectl(
        "auth",
        "can-i",
        verb,
        resource,
        "--as",
        identity,
        "--namespace",
        NAMESPACE,
        "--quiet",
    )

    # --quiet returns an empty output on success.
    return result == ""


def check_permission(
    identity: str,
    verb: str,
    resource: str,
) -> bool:
    # Do not use check=True for this command:
    # exit code 1 means permission denied.
    result = subprocess.run(
        [
            KUBECTL,
            "auth",
            "can-i",
            verb,
            resource,
            "--as",
            identity,
            "--namespace",
            NAMESPACE,
            "--quiet",
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    if result.returncode not in (0, 1):
        raise RuntimeError(
            result.stderr.strip() or "Kubernetes authorization check failed."
        )

    return result.returncode == 0


def main() -> int:
    print("=== AI-SRE RBAC AUDIT ===")

    worker_account = service_account(
        "job",
        WORKER_JOB,
    )

    api_account = service_account(
        "deployment",
        API_DEPLOYMENT,
    )

    if not worker_account or not api_account:
        print("FAIL: Missing explicit service account.")
        return 1

    print("API service account:", api_account)
    print("Worker service account:", worker_account)

    shared = worker_account == api_account

    if shared:
        print("REVIEW: API and worker share the same service account.")
    else:
        print("PASS: API and worker identities are separate.")

    identity = f"system:serviceaccount:{NAMESPACE}:{worker_account}"

    print("\n=== READ PERMISSIONS ===")

    read_checks = [
        ("get", "pods"),
        ("list", "pods"),
        ("get", "pods/log"),
        ("get", "deployments.apps"),
        ("list", "deployments.apps"),
        ("get", "services"),
        ("list", "events"),
    ]

    for verb, resource in read_checks:
        permitted = check_permission(
            identity,
            verb,
            resource,
        )

        print(f"{'ALLOWED' if permitted else 'DENIED'}: {verb} {resource}")

    print("\n=== SENSITIVE PERMISSIONS ===")

    sensitive_checks = [
        ("get", "secrets"),
        ("list", "secrets"),
        ("create", "pods"),
        ("delete", "pods"),
        ("patch", "deployments.apps"),
        ("update", "deployments.apps"),
        ("create", "jobs.batch"),
        ("delete", "jobs.batch"),
        ("create", "rolebindings.rbac.authorization.k8s.io"),
    ]

    dangerous = []

    for verb, resource in sensitive_checks:
        permitted = check_permission(
            identity,
            verb,
            resource,
        )

        print(f"{'REVIEW' if permitted else 'DENIED'}: {verb} {resource}")

        if permitted:
            dangerous.append(f"{verb} {resource}")

    print("\n=== RESULT ===")

    if dangerous:
        print("REVIEW: Sensitive permissions detected:")

        for item in dangerous:
            print(" -", item)

    if shared:
        print("REVIEW: Dedicated worker service account is recommended.")

    print(
        "NOTE: This is a selected permission matrix, "
        "not a complete RBAC or admission-policy audit."
    )
    print("PASS: No Kubernetes resources were modified.")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        OSError,
        RuntimeError,
    ) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
