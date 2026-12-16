
# FinStream AI-SRE — Operational Status

## Deployment Environment

FinStream is deployed on a local Kubernetes cluster named
`kind-finstream`.

The deployment includes Kafka, PostgreSQL, FastAPI,
the transaction producer and processor, Prometheus,
Alertmanager, Grafana, and the AI-SRE service.

## Verified AI-SRE Release

- Release commit: `33d0737dc981895c696ef0a9044e7e1e7fda8226`
- Release image: `finstream-ai-sre:rc-33d0737dc981`
- Kubernetes workload: `deployment/ai-sre-agent`
- Namespace: `finstream`
- Application port: `8010`
- Replicas: 1
- Deployment strategy: Recreate
- Persistent storage: `ai-sre-memory-pvc`

The release image was verified using OCI revision metadata,
container configuration inspection, and Kubernetes rollout checks.

## Investigation and Worker Boundaries

The AI-SRE deployment uses a dedicated ServiceAccount
with read-only diagnostic permissions.

The durable alert worker uses a separate ServiceAccount:
`ai-sre-worker`.

The manual worker Job is intentionally suspended by default.

Worker execution is explicitly initiated and bounded.
The preflight process verifies Kubernetes context, worker
configuration, and deployment readiness.

Automatic remediation is not enabled by the suspended worker.

## Persistence and Recovery

The AI-SRE service stores persistent state in SQLite:

- `/data/history.sqlite3`
- `/data/alert-inbox.sqlite3`

Both databases were successfully backed up and restored
during a recovery rehearsal.

SQLite integrity, schema consistency, and application-table
row counts were checked during the rehearsal.

## Validation Evidence

At the latest documented validation checkpoint:

- 1,068 Python tests passed
- Ruff checks passed
- Python dependency compatibility passed
- Locked AI-SRE dependency vulnerability audit passed
- Application-source GitHub Actions CI run `49352148660` passed
- AI-SRE container build and import smoke tests passed

The Python test suite reported one non-blocking
Starlette deprecation warning.

## Operational Limitations

- This is a local, production-style engineering project,
  not a publicly hosted production service.
- The manual alert worker remains suspended unless
  explicitly activated.
- The AI-SRE system does not grant unrestricted shell
  access or autonomous infrastructure remediation.
- Model evaluation results apply to controlled test scenarios
  and must not be presented as universal accuracy guarantees.

## Development Status

The AI-SRE feature branch was integrated into `main`
through PR #5 on 16 December 2026.

The local investigator and suspended worker retain their
accepted release image. Integration does not authorize
worker activation or autonomous remediation.

## Runtime Restart Investigation — 8 December 2026

### Observed event

The AI-SRE Pod recorded two historical container restarts.
The latest termination occurred on 8 December 2026 at
14:32:36 UTC with exit code 255 and reason `Unknown`.

### Infrastructure evidence

The local kind control-plane container started at
14:32:31 UTC.

Kubelet initialization began at approximately 14:32:33
UTC. Initial attempts failed while containerd was
unavailable or not initialized.

The Kubernetes API server was temporarily unreachable
during node startup.

Multiple FinStream workloads subsequently started at
approximately 14:32:54–56 UTC.

### Diagnosis

The synchronized application start times and kubelet
startup evidence strongly support a shared local
Kubernetes infrastructure restart.

No application-specific fault was established.
The upstream trigger of the kind-node restart remains
undetermined.

### Recovery verification

- Kubernetes node reported Ready.
- MemoryPressure, DiskPressure and PIDPressure were False.
- AI-SRE Deployment was available.
- AI-SRE health and metrics endpoints returned HTTP 200.
- No current resource-pressure condition was reported.

### Operational disposition

No AI-SRE application or resource-limit change is
required based on this evidence.

Preserve existing release configuration and persistent
storage. Continue normal monitoring.

The manual alert worker must remain suspended.

## Release Reconciliation — 14 December 2026

| Component | Recorded revision or image |
| --- | --- |
| Deployed investigator | `finstream-ai-sre:rc-702318e9184a` |
| Configured manual worker | `finstream-ai-sre:worker-verified-26ee32b` |
| Isolated E2E worker | `finstream-ai-sre:worker-e2e-fixed-69b2cd2` |
| Source revision at acceptance review | `fdb20b0` |

The source repository contains deadline-enforcement and
readiness-gate changes that postdate the deployed
investigator release.

The isolated E2E worker image must not be represented as
the currently configured manual worker image.

The local cluster reported all nine Deployments available,
all three PVCs Bound, and no manual worker Pods.

Final release image alignment and remote CI verification
remain outstanding.

Further acceptance evidence is recorded in
[Production Boundary Verification](production-boundary-verification.md).


## Final local workload acceptance - 15 December 2026

| Component | Accepted configuration |
| --- | --- |
| Application source | `33d0737dc981895c696ef0a9044e7e1e7fda8226` |
| Workload alignment | `32d05e471eabf82f9b3f01715ff19c90ad310261` |
| Investigator image | `finstream-ai-sre:rc-33d0737dc981` |
| Manual worker image | `finstream-ai-sre:rc-33d0737dc981` |
| Investigator | Running, one Ready replica |
| Manual worker | Suspended, no worker Pods |
| Deployments available | 9 of 9 |
| Original PVC bindings preserved | 3 of 3 |
| Investigator container restarts | 0 at inspection |
| Prometheus AI-SRE target | Up, no scrape error |

The investigator health and metrics endpoints returned HTTP 200.

Prometheus successfully scraped the `finstream-ai-sre` target at
`http://ai-sre-agent:8010/metrics`.

Both SQLite databases passed integrity verification. The original
backup checksums and isolated restore-rehearsal evidence were preserved.

The final application-table row counts were:

| Database table | Rows |
| --- | ---: |
| incident_memories | 0 |
| alert_archive | 0 |
| alert_delivery | 3 |
| alert_identity | 3 |
| alert_inbox | 3 |

These counts matched the pre-rollout backup baseline.

The suspended worker matched the normalized server-side creation
preview. Shell preflight, migration safety, runtime safety, execution
readiness and the worker security audit all passed.

The final worker has not executed a live investigation on this
release image. Readiness verification does not imply live worker
execution or autonomous remediation.

The successful application-source CI run was `49352148660`.
CI for the subsequent configuration and documentation commits is
a separate acceptance gate.

The earlier December 14 reconciliation record is retained as
historical evidence. Its pending local workload alignment items
are superseded by this acceptance record.

Main-branch integration was pending at this historical
checkpoint and was completed on 16 December 2026.

## Main-branch integration - 16 December 2026

- Pull request: #5, merged using a merge commit.
- Application source: `33d0737dc981895c696ef0a9044e7e1e7fda8226`.
- Accepted feature revision: `60a6d8ffd81e4b17bf6716f379888e3bc5ca346e`.
- Main merge revision: `15b65a582e6f3a7feac97c4ff1c2f0ed1562c6da`.
- Feature push CI: `49834610585`, seven successful jobs.
- Pull-request CI: `49835736556`, seven successful jobs.
- Main push CI: `49840818287`, seven successful jobs.

The accepted feature tree exactly matched the merged main tree.
Both merge parents and the original application-source ancestry
were preserved.

The application build inputs remained unchanged.

The investigator and manual worker continue to reference
`finstream-ai-sre:rc-33d0737dc981`.

This integration does not authorize worker activation, autonomous
remediation, or claims of production cloud readiness.

The existing operational limitations remain applicable.
