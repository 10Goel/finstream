"""Read-only Kubernetes readiness checks for manual AI-SRE execution."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

NAMESPACE = "finstream"
JOB = "ai-sre-alert-worker-manual"
DEPLOYMENT = "ai-sre-agent"
IDENTITY = "system:serviceaccount:finstream:ai-sre-worker"
IMAGE = "finstream-ai-sre:worker-verified-26ee32b"

KUBECTL = os.environ.get(
    "FINSTREAM_KUBECTL",
    str(Path.home() / ".local/bin/kubectl-1.34"),
)


def kubectl(*arguments: str) -> str:
    """Run a read-only kubectl command."""
    result = subprocess.run(
        [KUBECTL, *arguments],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return result.stdout.strip()


def resource(kind: str, name: str) -> dict:
    return json.loads(
        kubectl(
            "-n",
            NAMESPACE,
            "get",
            kind,
            name,
            "-o",
            "json",
        )
    )


def verify(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)
    print(f"PASS: {message}")


def can_i(
    verb: str,
    resource_name: str,
    *,
    subresource: str | None = None,
) -> bool:
    """Check RBAC authorization without treating denial as failure."""
    arguments = [
        KUBECTL,
        "auth",
        "can-i",
        verb,
        resource_name,
    ]

    if subresource is not None:
        arguments.append(f"--subresource={subresource}")

    arguments.extend(
        [
            f"--as={IDENTITY}",
            "-n",
            NAMESPACE,
        ]
    )

    result = subprocess.run(
        arguments,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )

    answer = result.stdout.strip().lower()

    if result.returncode == 0 and answer == "yes":
        return True

    if result.returncode == 1 and answer == "no":
        return False

    raise RuntimeError(
        "RBAC authorization check failed: "
        f"exit={result.returncode}, "
        f"stdout={result.stdout.strip()!r}, "
        f"stderr={result.stderr.strip()!r}"
    )


def main() -> int:
    verify(
        kubectl("config", "current-context") == "kind-finstream",
        "Correct Kubernetes context",
    )

    job = resource("job", JOB)
    spec = job["spec"]
    pod = spec["template"]["spec"]

    verify(
        spec.get("suspend") is True,
        "Worker remains suspended",
    )

    verify(
        spec.get("parallelism", 1) == 1 and spec.get("completions", 1) == 1,
        "Single execution configured",
    )

    verify(
        pod.get("restartPolicy") == "Never",
        "Automatic pod restart disabled",
    )

    verify(
        pod.get("serviceAccountName") == "ai-sre-worker",
        "Dedicated ServiceAccount configured",
    )

    containers = pod["containers"]

    verify(
        len(containers) == 1,
        "Exactly one worker container",
    )

    container = containers[0]

    verify(
        container["image"] == IMAGE,
        "Expected candidate image configured",
    )

    verify(
        container.get("command")
        == [
            "python",
            "-m",
            "services.ai_sre_agent.alert_worker_sigterm_cli",
        ],
        "SIGTERM-aware worker entrypoint",
    )

    arguments = container.get("args", [])

    def argument_value(flag: str) -> str:
        if arguments.count(flag) != 1:
            raise RuntimeError(f"Expected exactly one {flag}")
        index = arguments.index(flag) + 1
        if index >= len(arguments):
            raise RuntimeError(f"Missing value for {flag}")
        return arguments[index]

    verify(
        int(argument_value("--max-items")) == 1,
        "Worker processes at most one alert",
    )

    lease = float(argument_value("--lease-seconds"))
    timeout = float(argument_value("--investigation-timeout-seconds"))

    verify(
        0 < timeout < lease <= 3600,
        "Investigation timeout is within lease",
    )

    volumes = {item["name"]: item for item in pod.get("volumes", [])}

    mounts = {item["name"]: item for item in container.get("volumeMounts", [])}

    verify(
        volumes.get("memory", {}).get("persistentVolumeClaim", {}).get("claimName")
        == "ai-sre-memory-pvc"
        and mounts.get("memory", {}).get("mountPath") == "/data",
        "Shared persistent storage configured",
    )

    pvc = resource(
        "pvc",
        "ai-sre-memory-pvc",
    )

    verify(
        pvc["status"]["phase"] == "Bound",
        "Persistent volume is bound",
    )

    pods = json.loads(
        kubectl(
            "-n",
            NAMESPACE,
            "get",
            "pods",
            "-l",
            f"job-name={JOB}",
            "-o",
            "json",
        )
    )

    verify(
        not pods["items"],
        "No worker pods currently exist",
    )

    deployment = resource(
        "deployment",
        DEPLOYMENT,
    )

    desired = deployment["spec"].get("replicas", 1)
    status = deployment.get("status", {})

    verify(
        desired > 0
        and status.get("readyReplicas", 0) == desired
        and status.get("updatedReplicas", 0) == desired
        and status.get("observedGeneration", 0) >= deployment["metadata"]["generation"],
        "AI-SRE API deployment is ready",
    )

    allowed = [
        ("list", "pods", None),
        ("get", "pods", "log"),
        ("list", "events", None),
        ("get", "deployments.apps", None),
    ]

    forbidden = [
        ("get", "secrets", None),
        ("list", "secrets", None),
        ("create", "pods", None),
        ("delete", "pods", None),
        ("patch", "deployments.apps", None),
        ("create", "jobs.batch", None),
    ]

    for verb, name, subresource in allowed:
        verify(
            can_i(
                verb,
                name,
                subresource=subresource,
            ),
            f"Required permission: {verb} {name}"
            + (f"/{subresource}" if subresource else ""),
        )

    for verb, name, subresource in forbidden:
        verify(
            not can_i(
                verb,
                name,
                subresource=subresource,
            ),
            f"Forbidden permission denied: {verb} {name}",
        )

    print()
    print("PASS: Controlled execution readiness gate.")
    print("Worker remains suspended.")
    print("No Kubernetes resources modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
