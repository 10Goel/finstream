"""Read-only readiness checks for AI-SRE worker Job migration."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import yaml

KUBECTL = str(Path.home() / ".local/bin/kubectl-1.34")
NAMESPACE = "finstream"
JOB = "ai-sre-alert-worker-manual"

MANIFEST = Path("kubernetes/ai-sre-alert-worker-job.yaml")


def kubectl_json(*arguments: str) -> dict:
    """Read Kubernetes state without modifications."""
    result = subprocess.run(
        [
            KUBECTL,
            "-n",
            NAMESPACE,
            *arguments,
            "-o",
            "json",
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )

    return json.loads(result.stdout)


def main() -> int:
    """Require a suspended, pod-free Job before migration."""
    manifest = yaml.safe_load(MANIFEST.read_text())

    if manifest["kind"] != "Job":
        raise RuntimeError("Expected Kubernetes Job.")

    if manifest["metadata"]["name"] != JOB:
        raise RuntimeError("Unexpected Job name.")

    if manifest["metadata"]["namespace"] != NAMESPACE:
        raise RuntimeError("Unexpected namespace.")

    desired = manifest["spec"]
    pod = desired["template"]["spec"]

    if desired.get("suspend") is not True:
        raise RuntimeError("Desired Job is not suspended.")

    if pod["serviceAccountName"] != "ai-sre-worker":
        raise RuntimeError("Wrong worker ServiceAccount.")

    if pod["restartPolicy"] != "Never":
        raise RuntimeError("Unexpected restart policy.")

    if len(pod["containers"]) != 1:
        raise RuntimeError("Expected one worker container.")

    container = pod["containers"][0]

    if container["image"] != "finstream-ai-sre:worker-verified-26ee32b":
        raise RuntimeError("Unexpected worker image.")

    live = kubectl_json("get", "job", JOB)

    if live["spec"].get("suspend") is not True:
        raise RuntimeError("Live Job is not suspended.")

    pods = kubectl_json(
        "get",
        "pods",
        "-l",
        f"job-name={JOB}",
    )

    if pods.get("items"):
        raise RuntimeError("Worker pods still exist.")

    print("PASS: Desired manifest is suspended.")
    print("PASS: Dedicated worker identity configured.")
    print("PASS: Correct worker image configured.")
    print("PASS: Live Job remains suspended.")
    print("PASS: No worker pods exist.")
    print("PASS: Migration safety preconditions satisfied.")

    current_identity = live["spec"]["template"]["spec"].get("serviceAccountName")

    print(f"Live ServiceAccount: {current_identity}")
    print("Desired ServiceAccount: ai-sre-worker")
    print("No Kubernetes resources modified.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
