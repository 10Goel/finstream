"""Read-only Kubernetes AI-SRE worker security audit."""

from __future__ import annotations

import json
import os
import subprocess
import sys

KUBECTL = os.path.expanduser("~/.local/bin/kubectl-1.34")
NAMESPACE = "finstream"
JOB = "ai-sre-alert-worker-manual"

failures = []
warnings = []


def kubectl(*args):
    result = subprocess.run(
        [KUBECTL, *args],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return result.stdout


def get_resource(kind, name):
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


def verify(label, condition):
    print(f"{'PASS' if condition else 'FAIL'}: {label}")
    if not condition:
        failures.append(label)


def main():
    job = get_resource("job", JOB)
    api = get_resource("deployment", "ai-sre-agent")
    pvc = get_resource("pvc", "ai-sre-memory-pvc")

    spec = job["spec"]
    pod = spec["template"]["spec"]
    containers = pod["containers"]

    print("=== WORKER EXECUTION SAFETY ===")

    verify(
        "Worker Job suspended",
        spec.get("suspend") is True,
    )
    verify(
        "Single parallel execution",
        spec.get("parallelism", 1) == 1,
    )
    verify(
        "Single successful completion",
        spec.get("completions", 1) == 1,
    )
    verify(
        "No automatic container restart",
        pod.get("restartPolicy") == "Never",
    )
    verify(
        "Exactly one worker container",
        len(containers) == 1,
    )

    if len(containers) != 1:
        return 1

    container = containers[0]

    verify(
        "Expected candidate image",
        container.get("image") == "finstream-ai-sre:worker-candidate",
    )

    command = container.get("command", [])
    args = container.get("args", [])

    print("Worker command:", command)
    print("Worker arguments:", args)

    verify(
        "SIGTERM-aware worker entrypoint",
        any("alert_worker_sigterm_cli" in item for item in command),
    )
    verify(
        "One alert per invocation",
        any(args[i : i + 2] == ["--max-items", "1"] for i in range(len(args))),
    )

    print("\n=== CONTAINER SECURITY ===")

    security = container.get("securityContext", {})
    pod_security = pod.get("securityContext", {})

    verify(
        "Non-root execution",
        pod_security.get("runAsNonRoot") is True,
    )
    verify(
        "Dedicated UID 10001",
        pod_security.get("runAsUser") == 10001,
    )
    verify(
        "Privilege escalation disabled",
        security.get("allowPrivilegeEscalation") is False,
    )
    verify(
        "Read-only root filesystem",
        security.get("readOnlyRootFilesystem") is True,
    )
    verify(
        "Linux capabilities dropped",
        "ALL" in security.get("capabilities", {}).get("drop", []),
    )
    verify(
        "RuntimeDefault seccomp",
        pod_security.get("seccompProfile", {}).get("type") == "RuntimeDefault",
    )

    resources = container.get("resources", {})
    requests = resources.get("requests", {})
    limits = resources.get("limits", {})

    verify(
        "CPU request configured",
        bool(requests.get("cpu")),
    )
    verify(
        "Memory request configured",
        bool(requests.get("memory")),
    )
    verify(
        "CPU limit configured",
        bool(limits.get("cpu")),
    )
    verify(
        "Memory limit configured",
        bool(limits.get("memory")),
    )

    print("\n=== PERSISTENT STORAGE ===")

    verify(
        "Shared PVC is Bound",
        pvc.get("status", {}).get("phase") == "Bound",
    )

    volumes = {volume["name"]: volume for volume in pod.get("volumes", [])}

    mounts = container.get("volumeMounts", [])

    matching_volumes = [
        volume_name
        for volume_name, volume in volumes.items()
        if volume.get("persistentVolumeClaim", {}).get("claimName")
        == "ai-sre-memory-pvc"
    ]

    verify(
        "Expected existing PVC referenced",
        bool(matching_volumes),
    )
    verify(
        "PVC mounted at /data",
        any(
            mount.get("name") in matching_volumes and mount.get("mountPath") == "/data"
            for mount in mounts
        ),
    )

    api_container = api["spec"]["template"]["spec"]["containers"][0]

    def environment(container):
        return {
            entry["name"]: entry.get("value")
            for entry in container.get("env", [])
            if "value" in entry
        }

    worker_env = environment(container)
    api_env = environment(api_container)

    for name in (
        "FINSTREAM_AI_SRE_MEMORY_DB",
        "FINSTREAM_AI_SRE_ALERT_INBOX_DB",
    ):
        verify(
            f"Shared database path: {name}",
            bool(worker_env.get(name)) and worker_env.get(name) == api_env.get(name),
        )

    print("\n=== SERVICE ACCOUNT ===")

    worker_account = pod.get("serviceAccountName")
    api_account = api["spec"]["template"]["spec"].get("serviceAccountName")

    verify(
        "Explicit service account",
        bool(worker_account) and worker_account != "default",
    )

    if worker_account == api_account:
        warnings.append(
            "Worker shares the API service account; "
            "review permissions before execution."
        )

    verify(
        "No worker health probes",
        not any(
            probe in container
            for probe in (
                "livenessProbe",
                "readinessProbe",
                "startupProbe",
            )
        ),
    )

    print("\n=== RUNTIME STATUS ===")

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
        "No worker pods running or created",
        len(pods.get("items", [])) == 0,
    )

    print("\n=== AUDIT SUMMARY ===")

    for warning in warnings:
        print("REVIEW:", warning)

    if failures:
        print(f"FAIL: {len(failures)} security checks failed.")
        return 1

    print("PASS: All configured security assertions passed.")
    print("NOTE: RBAC permissions require separate review.")
    print("PASS: No resources were modified.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        OSError,
        KeyError,
        ValueError,
    ) as exc:
        print(
            f"FAIL: Audit could not complete: {exc}",
            file=sys.stderr,
        )
        sys.exit(1)
