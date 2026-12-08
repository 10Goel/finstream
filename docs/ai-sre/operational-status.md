
# FinStream AI-SRE — Operational Status

## Deployment Environment

FinStream is deployed on a local Kubernetes cluster named
`kind-finstream`.

The deployment includes Kafka, PostgreSQL, FastAPI,
the transaction producer and processor, Prometheus,
Alertmanager, Grafana, and the AI-SRE service.

## Verified AI-SRE Release

- Release commit: `702318e9184a581d9227917c6a4db6827e8f3fb7`
- Release image: `finstream-ai-sre:rc-702318e9184a`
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

- 1,057 Python tests passed
- Ruff checks passed
- Python dependency compatibility passed
- Locked AI-SRE dependency vulnerability audit passed
- GitHub Actions CI passed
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

The project is maintained on the `feature/ai-sre-agent`
branch pending completion of final documentation and
acceptance checks.

Merging into `main` is intentionally deferred.
