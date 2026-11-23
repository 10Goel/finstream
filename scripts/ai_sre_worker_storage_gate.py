"""Read-only persistent-storage preflight for the AI-SRE worker."""

from __future__ import annotations

import json
import subprocess
from pathlib import PurePosixPath

KUBECTL = str(__import__("pathlib").Path.home() / ".local/bin/kubectl-1.34")

NAMESPACE = "finstream"
JOB = "ai-sre-alert-worker-manual"
DEPLOYMENT = "ai-sre-agent"
PVC = "ai-sre-memory-pvc"

DATABASE_KEYS = (
    "FINSTREAM_AI_SRE_MEMORY_DB",
    "FINSTREAM_AI_SRE_ALERT_INBOX_DB",
)

EXPECTED_PATHS = {
    "FINSTREAM_AI_SRE_MEMORY_DB": "/data/history.sqlite3",
    "FINSTREAM_AI_SRE_ALERT_INBOX_DB": "/data/alert-inbox.sqlite3",
}


def kubectl(*args: str) -> dict:
    """Read one Kubernetes resource as JSON."""
    result = subprocess.run(
        [KUBECTL, "-n", NAMESPACE, *args, "-o", "json"],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return json.loads(result.stdout)


def require(condition: bool, message: str) -> None:
    """Fail closed when a preflight invariant is violated."""
    if not condition:
        raise RuntimeError(message)
    print(f"PASS: {message}")


def environment(container: dict) -> dict[str, str]:
    """Read literal environment variables without exposing secrets."""
    return {
        item["name"]: item["value"]
        for item in container.get("env", [])
        if "value" in item
    }


def validate_storage(pod: dict, label: str) -> dict[str, str]:
    """Validate one workload's shared SQLite storage configuration."""
    containers = pod["containers"]

    require(
        len(containers) == 1,
        f"{label}: exactly one container",
    )

    container = containers[0]
    env = environment(container)

    mounts = {
        item["name"]: item["mountPath"] for item in container.get("volumeMounts", [])
    }

    volumes = {item["name"]: item for item in pod.get("volumes", [])}

    valid_mounts = [
        name
        for name, path in mounts.items()
        if (
            path == "/data"
            and volumes.get(name, {}).get("persistentVolumeClaim", {}).get("claimName")
            == PVC
        )
    ]

    require(
        len(valid_mounts) == 1,
        f"{label}: expected PVC mounted at /data",
    )

    for key in DATABASE_KEYS:
        path = env.get(key)
        require(
            path == EXPECTED_PATHS[key],
            f"{label}: {key} matches expected path",
        )

        require(
            PurePosixPath(path).parent == PurePosixPath("/data"),
            f"{label}: database file resides in /data",
        )

    return {key: env[key] for key in DATABASE_KEYS}


def main() -> int:
    """Verify storage assumptions without changing resources."""
    context = subprocess.run(
        [KUBECTL, "config", "current-context"],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout.strip()

    require(
        context == "kind-finstream",
        "Expected kind-finstream Kubernetes context",
    )

    job = kubectl("get", "job", JOB)
    deployment = kubectl("get", "deployment", DEPLOYMENT)
    pvc = kubectl("get", "pvc", PVC)

    require(
        job["spec"].get("suspend") is True,
        "Worker Job remains suspended",
    )

    require(
        job["spec"].get("parallelism", 1) == 1
        and job["spec"].get("completions", 1) == 1,
        "Worker Job has bounded execution configuration",
    )

    require(
        job["spec"]["template"]["spec"].get("serviceAccountName") == "ai-sre-worker",
        "Worker uses dedicated ServiceAccount",
    )

    require(
        pvc["status"]["phase"] == "Bound",
        "Persistent volume claim is bound",
    )

    require(
        pvc["spec"]["accessModes"] == ["ReadWriteOnce"],
        "PVC uses expected ReadWriteOnce access mode",
    )

    api_pod = deployment["spec"]["template"]["spec"]
    worker_pod = job["spec"]["template"]["spec"]

    api_paths = validate_storage(api_pod, "API")
    worker_paths = validate_storage(worker_pod, "Worker")

    require(
        api_paths == worker_paths,
        "API and worker reference identical database paths",
    )

    pods = kubectl(
        "get",
        "pods",
        "-l",
        f"batch.kubernetes.io/job-name={JOB}",
    )

    require(
        len(pods.get("items", [])) == 0,
        "No worker Job pods exist",
    )

    print()
    print("PASS: Read-only storage preflight completed.")
    print("Worker execution remains suspended.")
    print("No Kubernetes resources or databases modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
