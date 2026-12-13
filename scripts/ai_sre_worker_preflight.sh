#!/usr/bin/env bash
set -euo pipefail

K="${K:-$HOME/.local/bin/kubectl-1.34}"

NAMESPACE="finstream"
JOB="ai-sre-alert-worker-manual"
IMAGE="finstream-ai-sre:worker-verified-26ee32b"

echo "=== FinStream AI-SRE Worker Preflight ==="

context=$("$K" config current-context)
test "$context" = "kind-finstream"
echo "PASS: Expected Kubernetes context"

suspended=$("$K" -n "$NAMESPACE" get job "$JOB" \
  -o jsonpath='{.spec.suspend}')

test "$suspended" = "true"
echo "PASS: Worker Job suspended"

image=$("$K" -n "$NAMESPACE" get job "$JOB" \
  -o jsonpath='{.spec.template.spec.containers[0].image}')

test "$image" = "$IMAGE"
echo "PASS: Correct worker image"

restart=$("$K" -n "$NAMESPACE" get job "$JOB" \
  -o jsonpath='{.spec.template.spec.restartPolicy}')

test "$restart" = "Never"
echo "PASS: No automatic container restart"

service_account=$("$K" -n "$NAMESPACE" get job "$JOB" \
  -o jsonpath='{.spec.template.spec.serviceAccountName}')

test "$service_account" = "ai-sre-worker"
echo "PASS: Dedicated service account"

pods=$("$K" -n "$NAMESPACE" get pods \
  -l "job-name=$JOB" \
  -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{end}')

test -z "$pods"
echo "PASS: No worker pods created"

docker exec finstream-control-plane \
  crictl images \
  | awk '
    $1 == "docker.io/library/finstream-ai-sre" &&
    $2 == "worker-candidate" {
        found = 1
    }
    END {
        exit !found
    }
  '

echo "PASS: Candidate image available in kind"

"$K" -n "$NAMESPACE" rollout status \
  deployment/ai-sre-agent \
  --timeout=30s

echo "PASS: API deployment rollout healthy"

echo
echo "PASS: Non-mutating runtime preflight completed."
echo "Worker remains suspended."
