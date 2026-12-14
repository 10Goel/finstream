"""Read-only Kubernetes safety gate for the suspended AI-SRE worker."""

from __future__ import annotations

import json
import os
import subprocess
import sys

KUBECTL = os.path.expanduser("~/.local/bin/kubectl-1.34")
NAMESPACE = "finstream"
JOB = "ai-sre-alert-worker-manual"
IDENTITY = "system:serviceaccount:finstream:ai-sre-worker"


def command(*args: str) -> str:
    result = subprocess.run(
        [KUBECTL, *args],
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    return result.stdout.strip()


def resource(kind: str, name: str) -> dict:
    return json.loads(
        command(
            "-n",
            NAMESPACE,
            "get",
            kind,
            name,
            "-o",
            "json",
        )
    )


def check(condition: bool, description: str) -> None:
    if not condition:
        raise RuntimeError(f"FAIL: {description}")
    print(f"PASS: {description}")


def allowed(verb: str, resource_name: str) -> bool:
    result = subprocess.run(
        [
            KUBECTL,
            "auth",
            "can-i",
            verb,
            "pods" if resource_name == "pods/log" else resource_name,
            *(["--subresource=log"] if resource_name == "pods/log" else []),
            f"--as={IDENTITY}",
            "-n",
            NAMESPACE,
        ],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )

    answer = result.stdout.strip().lower()

    if answer not in {"yes", "no"}:
        raise RuntimeError(f"Authorization query failed: {verb} {resource_name}")

    return answer == "yes"


def main() -> int:
    check(
        command("config", "current-context") == "kind-finstream",
        "Expected Kubernetes context",
    )

    job = resource("job", JOB)
    spec = job["spec"]
    pod = spec["template"]["spec"]

    check(spec.get("suspend") is True, "Job suspended")
    check(spec.get("parallelism", 1) == 1, "Single parallel execution")
    check(spec.get("completions", 1) == 1, "Single completion")

    check(
        pod["serviceAccountName"] == "ai-sre-worker",
        "Dedicated worker ServiceAccount",
    )
    check(
        pod["restartPolicy"] == "Never",
        "No automatic container restart",
    )
    check(
        len(pod["containers"]) == 1,
        "Exactly one worker container",
    )

    container = pod["containers"][0]

    check(
        container["image"] == "finstream-ai-sre:worker-verified-26ee32b",
        "Candidate image configured",
    )

    check(
        container.get("command")
        == [
            "python",
            "-m",
            "services.ai_sre_agent.alert_worker_sigterm_cli",
        ],
        "SIGTERM-aware entrypoint",
    )

    expected_args = [
        "--max-items",
        "1",
        "--lease-seconds",
        "300",
        "--investigation-timeout-seconds",
        "180",
    ]

    check(
        container.get("args") == expected_args,
        "Bounded worker arguments",
    )

    security = container["securityContext"]
    pod_security = pod["securityContext"]

    check(
        pod_security.get("runAsNonRoot") is True
        and pod_security.get("runAsUser") == 10001,
        "Non-root worker",
    )
    check(
        security.get("allowPrivilegeEscalation") is False,
        "Privilege escalation disabled",
    )
    check(
        security.get("readOnlyRootFilesystem") is True,
        "Read-only root filesystem",
    )
    check(
        "ALL" in security.get("capabilities", {}).get("drop", []),
        "Linux capabilities dropped",
    )
    check(
        pod_security.get("seccompProfile", {}).get("type") == "RuntimeDefault",
        "RuntimeDefault seccomp",
    )

    mounts = {m["name"]: m["mountPath"] for m in container.get("volumeMounts", [])}

    volumes = {v["name"]: v for v in pod.get("volumes", [])}

    matching_volumes = [
        name
        for name, volume in volumes.items()
        if volume.get("persistentVolumeClaim", {}).get("claimName")
        == "ai-sre-memory-pvc"
        and mounts.get(name) == "/data"
    ]

    check(bool(matching_volumes), "Shared PVC mounted at /data")

    pvc = resource("pvc", "ai-sre-memory-pvc")
    check(
        pvc["status"]["phase"] == "Bound",
        "Persistent volume bound",
    )

    pods = json.loads(
        command(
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

    check(
        not pods.get("items"),
        "No worker pods created",
    )

    required = [
        ("list", "pods"),
        ("get", "pods/log"),
        ("list", "events"),
        ("get", "deployments.apps"),
    ]

    forbidden = [
        ("get", "secrets"),
        ("list", "secrets"),
        ("create", "pods"),
        ("delete", "pods"),
        ("patch", "deployments.apps"),
        ("create", "jobs.batch"),
    ]

    for verb, target in required:
        check(
            allowed(verb, target),
            f"Allowed: {verb} {target}",
        )

    for verb, target in forbidden:
        check(
            not allowed(verb, target),
            f"Denied: {verb} {target}",
        )

    print("\nPASS: Worker runtime safety gate completed.")
    print("Worker execution remains suspended.")
    print("No Kubernetes resources modified.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (
        RuntimeError,
        KeyError,
        ValueError,
        subprocess.SubprocessError,
    ) as exc:
        print(f"\nFAIL: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
