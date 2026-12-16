# FinStream AI-SRE Architecture

**Architecture status:** Implemented investigation platform with guarded manual worker; autonomous remediation is not implemented or verified
**Documentation updated:** 14 December 2026
**Repository:** [10Goel/finstream](https://github.com/10Goel/finstream)
**Working branch at last verification:** `feature/ai-sre-agent`
**Evidence basis:** Repository paths, terminal outputs, benchmark summaries, and Kubernetes/CI checks supplied during FinStream development. Items not verified directly against the current repository are marked as such.

> **Scope statement:** FinStream AI-SRE performs evidence-grounded operational investigation. It is **not** a general-purpose autonomous Kubernetes operator and does **not** currently execute model-selected remediation commands. Its guarded alert-worker Job remains suspended by default. Design proposals in this document must not be mistaken for shipped features.

## 1. Purpose and engineering goals

FinStream is a local, production-style learning and portfolio platform for simulated financial transaction monitoring. It combines Kafka streaming, anomaly detection, PostgreSQL persistence, FastAPI, Docker, Kubernetes, Prometheus, Grafana, Alertmanager and CI.

The AI-SRE subsystem adds a separate operational investigation service that collects structured evidence about the FinStream platform, retrieves trusted runbooks and historical incident context, and uses an optional local language model to help select or explain evidence-grounded diagnoses. Deterministic application code owns permissions, validation, lifecycle constraints, safety gates and telemetry. The model does not own infrastructure credentials or an unrestricted execution interface.

The development environment is WSL Ubuntu on Windows with Docker and a local `kind` Kubernetes cluster. The project is designed to be runnable without paid AWS infrastructure. This is a local engineering demonstration, not proof of a production cloud deployment.

## 2. Current implementation at a glance

| Area | Status | Verified evidence or limitation |
| --- | --- | --- |
| Kafka → processor → PostgreSQL → API | Implemented | Platform deployments and services reported available in `finstream` |
| Prometheus, Alertmanager, Grafana | Implemented | Deployments available; AI-SRE `/metrics` returned HTTP 200 |
| AI-SRE FastAPI service | Implemented | `services.ai_sre_agent.production:create_production_app`, listening on port 8010; `/health` returned HTTP 200 |
| Prometheus, Kubernetes, logs, Kafka and PostgreSQL diagnostic tools | Implemented | Named modules and their imports verified; full behavior is bounded by tests and RBAC |
| Trusted runbook retrieval | Implemented | `docs/runbooks/` packaged in release image; deterministic retrieval and citations exercised in evaluations |
| Historical incident memory | Implemented | SQLite history database and deterministic retrieval; persistent database validated in running pod |
| Model provider | Implemented | Ollama provider; `qwen3:1.7b` used in recorded local benchmarks |
| Grounded reasoning and safe abstention | Implemented/tested | Recorded deterministic gates and real-model benchmark passes; see §12 |
| Alertmanager webhook and inbox/worker code | Implemented with controlled execution | Webhook token configured; alert inbox SQLite file exists; manual worker CLI and suspended Job verified. Synthetic alert persistence and isolated worker E2E subsequently passed; in-flight termination and lease recovery remain unverified |
| AI-SRE security | Implemented/verified in local cluster | Dedicated ServiceAccounts, restricted Kubernetes access, UID/GID 10001, read-only root filesystem, dropped capabilities, RuntimeDefault seccomp |
| Container release and CI | Implemented/verified | Exact Git revision OCI label, pinned AI-SRE dependency lock, successful GitHub Actions workflow including AI-SRE image build |
| Human-approved remediation executor | **Not verified as implemented** | Architectural design only; no evidence of an enabled write-capable remediation service |
| Automated recovery verification after remediation | **Not verified as implemented** | Planned lifecycle, distinct from ordinary health probes and investigation validation |
| Git/deployment-change diagnostic tool | **Design / verify before claiming** | Earlier architecture proposed it; current verified module list does not establish a production Git diagnostic tool |

**Interpretation of status:** “Implemented” means code or a deployed component has been observed; “verified” identifies a particular successful test/check, not a blanket production certification. The architecture describes both current components and longer-term contracts.

## 3. Platform and service boundaries

```text
Simulated Transaction Generator
             |
             v
         Apache Kafka
             |
             v
     Stream Processor ---------> Dead-Letter Queue
             |
             v
         PostgreSQL
             |
             v
          FastAPI API

Workload metrics and health
             |
             v
          Prometheus ---> Grafana
             |
             v
        Alerting Rules
             |
             v
         Alertmanager
             |
             v
    Authenticated webhook / guarded alert inbox
             |
             v
    AI-SRE API + investigation runtime
             |
       +-----+----------------------+------------------+
       |                            |                  |
       v                            v                  v
  Read-only diagnostics      Approved runbooks    Incident memory
  Prometheus / K8s /         docs/runbooks/       SQLite on PVC
  Logs / Kafka / DB                 |                  |
       +----------------------------+------------------+
                                    |
                                    v
                        Grounded candidate selection
                        + optional Ollama model
                                    |
                                    v
                      Validated findings / abstention
                                    |
                                    v
                       Observability and audit data

No automatic infrastructure mutation is implied by this flow.
```

### 3.1 Trust and execution boundaries

1. **Alert delivery:** External Alertmanager payloads enter via an authenticated, validated webhook boundary.
2. **Investigation orchestration:** Deterministic application code normalizes input, bounds execution, selects allowable operations and handles failures.
3. **Diagnostic access:** Tool modules perform narrowly scoped read-only observations using explicitly provisioned credentials and RBAC.
4. **Retrieval:** Runbooks are trusted project documentation; incident history is contextual, not proof of a current failure.
5. **Reasoning:** Local Ollama model output is an untrusted candidate until validated against evidence and output constraints.
6. **State and storage:** SQLite files live under `/data` on a persistent volume; operational state must not depend on LLM conversation memory.
7. **Future remediation:** Any future write-capable executor must be isolated behind human authorization and a separate service identity.

## 4. Implemented repository structure

The following paths have been observed during development; the abbreviated tree is **illustrative**, not an exhaustive listing.

```text
services/ai_sre_agent/
  production.py
  runtime.py
  composition.py
  execution.py
  investigation_service.py
  alert_worker.py
  alert_worker_runner.py
  alert_worker_runtime.py
  alert_worker_cli.py
  alert_worker_sigterm_cli.py
  investigation/evidence_collector.py
  tools/prometheus.py
  tools/kubernetes.py
  tools/logs.py
  tools/kafka.py
  tools/postgres.py
  retrieval/runbooks.py
  evaluation/
  observability/
  ... reasoning and memory components ...

docs/runbooks/
  catalog.json
  api-high-latency.md
  dlq-activity.md
  kafka-dependency-impairment.md
  postgres-dependency-impairment.md
  processor-unavailable.md
  producer-delivery-failure.md

docker/ai-sre/
  Dockerfile
  requirements.lock

kubernetes/
  ai-sre.yaml
  ai-sre-pvc.yaml
  ai-sre-rbac.yaml
  ai-sre-worker-rbac.yaml
  ai-sre-alert-worker-job.yaml
  ai-sre-postgres-role-job.yaml

scripts/
  ai_sre_real_grounding_benchmark.py
  ai_sre_real_rag_benchmark.py
  ai_sre_worker_preflight.sh
  ai_sre_worker_execution_readiness.py
  ai_sre_worker_migration_gate.py
  ai_sre_worker_rbac_audit.py
  ai_sre_worker_rbac_gate.py
  ai_sre_worker_runtime_gate.py
  ai_sre_worker_security_audit.py
  ai_sre_worker_storage_gate.py
```

Additional modules and tests exist. Readers should inspect the current repository before treating any abbreviated path as the complete module inventory.

## 5. Operational incident flow

### 5.1 Current guarded flow

```text
Prometheus alert or other operational signal
    -> Alertmanager delivery
    -> authenticated webhook validation and normalization
    -> durable inbox / incident context (where configured)
    -> bounded manual worker (Job suspended unless explicitly enabled)
    -> read-only evidence collection
    -> runbook + historical incident retrieval
    -> candidate reasoning / model provider
    -> evidence and citation validation
    -> accepted diagnosis or safe abstention
    -> structured telemetry and retained investigation data
```

The exact state-transition schema, duplicate-notification handling and API response fields are defined by the corresponding implementation and tests, not by the conceptual labels below. **Do not claim that the worker automatically processes alerts just because the API Deployment is healthy:** the observed `ai-sre-alert-worker-manual` Job has `spec.suspend: true` and creates no worker Pods while suspended.

### 5.2 Conceptual investigation states

`RECEIVED`, `INVESTIGATING`, `DIAGNOSED`, `FAILED`, `CLOSED` and related state names describe the architecture’s lifecycle intent. They are **not asserted here as the exact values of the currently deployed storage schema**. A later approved-remediation workflow might add `AWAITING_APPROVAL`, `REMEDIATING`, `VERIFYING` and `RESOLVED` subject to explicit state-transition tests.

A resolved Alertmanager notification is not independent proof that the underlying workload recovered. A successful tool call is not proof that its target is healthy. A model failure is not evidence that FinStream itself failed.

## 6. Evidence collection and diagnostic tools

### 6.1 Tool design contract

Each diagnostic operation should have a specific purpose, typed/validated arguments, a scoped target, bounded execution time, bounded output size, observable errors, recorded provenance and clear success/failure semantics. Unrestricted commands such as `execute_shell(anything)` and arbitrary `kubectl` or SQL execution are outside the supported model tool contract.

The implemented diagnostic modules cover:

| Source | Evidence sought | Guardrails |
| --- | --- | --- |
| Prometheus | Target health, service metrics, latency, producer failures, processor and DLQ signals | Read-only queries, bounded query windows and results |
| Kubernetes | Workload status, desired/available replicas, restarts, events, pod logs | Namespace-scoped RBAC, no mutation via investigator |
| Logs | Timestamped application errors, repeated patterns and contextual warnings | Time/line limits; treat content as untrusted input |
| Kafka | Broker/topic metadata, connectivity, consumer state where supported | No topic deletion, publication or offset mutation |
| PostgreSQL | Connectivity and safe database operational observations | Restricted diagnostic identity; no arbitrary model-generated SQL |

Specific public Python method names should be copied from source rather than guessed from their responsibilities. A proposed Git/deployment-change correlation tool is not included as a verified production capability until its implementation and tests are inspected.

### 6.2 Evidence and provenance

An evidence record should identify its origin, collection operation, time window, affected component, observation and any stable source reference. Conceptual example (not a serialized current schema):

```json
{
  "evidence_id": "ev-example-001",
  "source": "prometheus",
  "operation": "service_health_check",
  "service": "producer",
  "observed_at": "2026-12-05T16:00:00Z",
  "summary": "Producer scrape target unavailable",
  "provenance": { "metric": "up", "job": "finstream-producer" }
}
```

Evidence classes must not be conflated:

- **Direct observation:** retrieved metric, Kubernetes status, log entry or validated database response.
- **Derived observation:** deterministic analysis combining direct observations.
- **Runbook/historical context:** guidance or prior symptoms; never live proof.
- **Model interpretation:** candidate diagnosis or explanation, requiring validation.

Tool timeouts, denied permissions and parsing errors must be reported as **diagnostic failures**, not silently rewritten as evidence of a service outage. Conflicting facts should reduce certainty or cause further investigation or abstention.

## 7. Retrieval-augmented investigation and local model

### 7.1 Trusted runbooks

`docs/runbooks/` contains a catalog and approved operational guides packaged into the release image. Retrieval uses the project’s deterministic runbook machinery; returned runbook references/citations must point to trusted retrieved sources. Documentation context must not masquerade as live telemetry. Runbooks guide investigation; they do not authorize changes to infrastructure.

### 7.2 Historical incident memory

The AI-SRE memory layer uses SQLite persistence and deterministic retrieval to provide context about prior incidents. Similar symptoms may help prioritize an investigation, but neither a matching historical incident nor its earlier diagnosis proves the present root cause. Historical text must be isolated from tool authorization and model instructions.

The running service was verified with these files on its persistent `/data` mount:

```text
/data/history.sqlite3
/data/alert-inbox.sqlite3
```

Both passed SQLite integrity checks in the rollout validation. Their presence and validity do **not** prove that every possible concurrent-worker, backup or disaster-recovery failure mode has been tested.

### 7.3 Model-provider separation

The implementation supports an Ollama model-provider path and recorded benchmarks using `qwen3:1.7b`. Model-specific HTTP interactions, output parsing and timeouts belong in the provider layer. Candidate selection, evidence validation, allowed tools, citation requirements and safety decisions belong in deterministic application logic.

The model must not be allowed to manufacture citations, grant itself tools or treat hostile logs/webhook fields as instructions. Where evidence is inadequate or contradictory, the correct outcome may be **ABSTAIN** rather than a confident but unsupported root-cause claim.

## 8. Alertmanager ingestion and guarded worker

### 8.1 API integration

The deployed AI-SRE FastAPI application conditionally registers `POST /internal/alerts` as its authenticated alert-ingestion endpoint.

The application uses the Uvicorn factory entrypoint:

`services.ai_sre_agent.production:create_production_app`

The Kubernetes Deployment obtains the webhook token from
the `ai-sre-webhook-auth` Secret. The token must never be
included in logs, documentation, or diagnostic output.

The handler enforces a maximum request body of 1 MiB and
a maximum batch size of 128 alerts. Invalid payloads are
rejected, while transient ingestion failures return HTTP
503 with a Retry-After header.

The route is registered only when an alert webhook token is configured. If the token is absent, the endpoint is not registered. When the route is enabled, the alert handler validates the supplied token using constant-time comparison and rejects unauthorized requests with HTTP 401.

The runtime requires a durable alert inbox when webhook ingestion is enabled.

The `/health` and `/metrics` endpoints remain separately available. Successful health checks do not independently verify webhook delivery, alert persistence or worker execution.

The remediation package contains authorization, permit, safety, execution-arm, registry, audit and Kubernetes transport components. The inspected production application composition does not directly instantiate or expose these components. This does not establish that all remediation safety or execution workflows have been validated for live use.

The manual alert worker remains suspended; automated remediation is not an enabled production capability.

### 8.2 Manual worker as a safety control

The manual worker Job is named `ai-sre-alert-worker-manual`. At the last verification:

```text
Job suspended: true
Worker Pods: none
Dedicated worker ServiceAccount: ai-sre-worker
```

Its CLI exposes bounded execution controls such as maximum items, claim-lease duration and investigation timeout. The runtime and preflight scripts provide additional readiness and safety checks. The worker must not be implicitly unsuspended as part of deployment, documentation updates or CI.

A verified preflight run passed checks for Kubernetes context, suspended Job, expected worker image, nonautomatic restart behavior, dedicated ServiceAccount, absence of worker Pods, image availability in `kind`, and healthy investigator Deployment.

### 8.3 Manual activation policy

Before any deliberate manual worker execution, require an explicit operational decision, current backup verification, an expected alert payload/test scope, reviewed RBAC, valid image identity, bounded processing limits and a documented rollback/stop procedure. **This document does not authorize activating the Job.**

## 9. Security architecture

### 9.1 Kubernetes identities and permissions

The investigator and worker have separate ServiceAccounts: `ai-sre-agent` and `ai-sre-worker`. Verified investigator Pod configuration includes:

```text
runAsNonRoot: true
runAsUser: 10001
runAsGroup: 10001
fsGroup: 10001
seccompProfile: RuntimeDefault
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities.drop: [ALL]
```

The `ai-sre-agent` Pod uses a projected Kubernetes identity token because read-only diagnostic access needs Kubernetes authentication; `automountServiceAccountToken: true` was observed. This is an intentional difference from FinStream services that do not need cluster API access. Security must come from restricted ServiceAccounts and RBAC, not from falsely claiming the token is disabled.

Observed `kubectl auth can-i` permissions for the investigator and worker included selected **read** operations on pods, deployments, events and pod logs. No successful write operations were reported in the tested verb/resource matrix. That matrix was not an exhaustive formal proof of all Kubernetes permissions. The investigator must not receive `cluster-admin` or general-purpose mutation privileges.

### 9.2 Other boundaries

- Keep Kubernetes credentials and database passwords inside application-controlled configuration, not model prompts.
- Treat logs, metric labels, Kafka messages, webhook fields, Git messages and retrieved history as untrusted strings.
- Validate schema and namespace/target allow-lists before executing diagnostic operations.
- Avoid unrestricted shell, Kafka writes, arbitrary SQL and arbitrary workload mutations.
- Use separate, minimally scoped credentials for PostgreSQL diagnostics.
- Avoid storing secrets and raw sensitive prompts in Prometheus labels or logs.
- Preserve CI and release provenance so a deployed image can be traced back to its source revision.

## 10. Persistence, backup and restore

The investigator uses the `ai-sre-memory-pvc`, verified `Bound` with **512 MiB** capacity and a mounted writable `/data` directory. The local deployment uses a single replica and a `Recreate` strategy; this reduces simultaneous access during an image replacement but is not a substitute for a concurrency design.

Prior to the verified release deployment, live SQLite files were snapshotted using SQLite’s backup API, copied outside Kubernetes to a restricted directory under `~/finstream-release-backups/<revision>/`, hashed and checked with `PRAGMA integrity_check`. A separate restore rehearsal recreated both databases and compared their schema and application table row counts. The two backups and restored copies passed those checks. These are **local restore-test results**, not an automatically scheduled backup service or off-machine disaster recovery guarantee.

If a future release changes database schemas, provide an explicit migration, rollback-compatibility and backup-validation plan. Never delete or replace the live PVC as an incidental step in an image rollout.

## 11. Observability

Prometheus and Grafana monitor the core platform; Alertmanager routes configured alerts. The AI-SRE service exposes `/metrics`, and the deployed logs showed repeated successful `/metrics` and `/health` requests. Instrumentation work has included model, retriever, reasoning, investigation, and repair/diagnostic observability tests.

AI-SRE metrics should make these categories visible when the corresponding instrumentation is present:

- Alert ingestion and inbox processing outcomes.
- Investigation count, duration, completion/failure and abstention.
- Diagnostic tool requests, failures, timeouts and latency.
- Model-provider requests, errors and latency.
- Retrieval outcomes and citation/grounding failures.
- Worker claim/lease and repair telemetry where exposed.

**Metric-name caution:** the original design listed *potential* `finstream_ai_*` series. This revision does not assert that each proposed metric name exists. Verify exact metric names with the current `/metrics` output and tests before documenting Grafana queries. Use bounded label sets such as a controlled tool name; never use incident IDs, raw logs, prompts or secret values as Prometheus labels.

## 12. Quality gates and recorded evidence

### 12.1 Deterministic and real-model evaluation

Recorded evaluation work included deterministic benchmark families, multi-source retrieval, historical-memory integration, grounding/citation checks, safe abstention, deadline/cancellation handling and a real local model (`qwen3:1.7b`). The reported **60/60 real-model grounding gate passed across three runs**, with zero reported reasoner errors, evidence leaks and citation-namespace violations in that gate. The separately checked trusted RAG benchmark document recorded 3 runs × 5 scenarios = 15 scenario evaluations, with 100% reported selection accuracy, safe abstention, retrieval top-1 accuracy and citation integrity for that **specific benchmark**.

These figures represent the scenarios and dates of the recorded evaluations. They are not a general claim of 100% root-cause accuracy across arbitrary real-world incidents or a certification of automated remediation.

### 12.2 Latest local software verification

The latest supplied terminal output showed:

```text
Ruff:                All checks passed
pytest:              1068 passed, 1 warning
pip check:           No broken requirements found
git diff --check:    Clean
```

The one warning was a Starlette `TestClient` / `httpx` deprecation warning, not a test failure. In prior validation, the AI-SRE locked dependencies also passed `pip-audit` with no known vulnerabilities reported at that check time. A clean audit is time-bounded and does not guarantee future vulnerability absence.

### 12.3 CI

`.github/workflows/ci.yml` has been extended to audit the locked AI-SRE dependencies, add `ai-sre` to the Docker-build matrix and run a restricted container import smoke check. The supplied GitHub Actions run **#94** for commit `3685fa6` showed all jobs passing, including Python tests, Docker Compose validation, four image builds and the full-stack smoke test.

That CI run applies to its historical commit.

The subsequent application-source revision `33d0737dc981895c696ef0a9044e7e1e7fda8226` passed GitHub
Actions CI run `49352148660`, including dependency audits, regression
tests, Docker Compose validation, four image builds and the
full-stack smoke test.

The later workload alignment and documentation revisions require
their own exact-commit CI acceptance.

## 13. OCI release and Kubernetes deployment

### 13.1 Release image design

The AI-SRE Dockerfile uses `python:3.12-slim`, a non-root UID/GID of `10001`, a dedicated `docker/ai-sre/requirements.lock`, packaged services and approved runbooks, and `/app` as its working directory. Release builds accept `VCS_REF` and label images with OCI title, description, source and Git revision. The recorded repository source is `https://github.com/10Goel/finstream`.

The audited lock was recorded with **39 pinned dependency entries**, and a release image was verified to contain exactly the locked dependency inventory. A lock without hashes is version-pinned but does not by itself guarantee artifact-level supply-chain integrity.

### 13.2 Historical release provenance and local rollout

The release image used in the demonstrated rollout was:

```text
Git commit: 702318e9184a581d9227917c6a4db6827e8f3fb7
Image tag:  finstream-ai-sre:rc-702318e9184a
```

The image was built locally, loaded into `kind`, inspected in the node runtime and deployed using a generated release manifest derived from `kubernetes/ai-sre.yaml` without overwriting that source manifest. Docker's host image ID and containerd's runtime image/config ID were observed to differ; this is **not**, by itself, evidence of a content mismatch. The OCI revision label was verified in the node runtime.

The Kubernetes Deployment rolled out successfully, with one Ready Pod, zero restarts in post-rollout checks, a matching release image reference, a valid EndpointSlice on port 8010 and a Bound memory PVC. The worker Job remained suspended. The initial startup-probe connection refusal during rollout was transient; subsequent health and metrics checks returned HTTP 200.

**Versioning rule:** `702318e...` is the provenance of the earlier recorded deployment, not the currently accepted release. Later Git commits (including CI, operational documentation, preflight and README updates) do not automatically change that already deployed image. Always compare the current deployment, OCI revision and Git HEAD separately before claiming a new deployment.

### 13.2.1 Accepted local release - 15 December 2026

- Application source revision: `33d0737dc981895c696ef0a9044e7e1e7fda8226`
- Release image: `finstream-ai-sre:rc-33d0737dc981`
- Workload alignment revision: `32d05e471eabf82f9b3f01715ff19c90ad310261`
- Successful application-source CI run: `49352148660`
- Runtime: Python 3.12
- Locked dependency entries verified: 39

The image was built from a committed Git archive, inspected locally,
loaded into kind and verified using node-runtime OCI revision metadata.

The investigator was rolled out using an image-only Deployment change.
Running source hashes, container security controls, health and metrics
endpoints, dependency reachability and persistent database integrity
were verified.

The manual worker was recreated in a suspended state using the same
accepted image. Its normalized live specification matched the accepted
server-side preview. All five worker readiness and security gates passed.

The final worker configuration has not executed a live investigation
using this image. Earlier isolated worker evidence remains historical.

Final operational acceptance confirmed:

- All nine Deployments available.
- All three original PVC identities and bindings preserved.
- Investigator health and metrics endpoints returning HTTP 200.
- Investigator Ready with zero container restarts at inspection.
- Prometheus target `finstream-ai-sre` healthy.
- No Prometheus scrape error.
- Both SQLite databases passing integrity checks.
- Application-table row counts unchanged from the backup baseline.
- Manual worker suspended with no worker Pods.

For a fresh local kind environment, the accepted image can be built
from its original source revision, rather than from the current
documentation or configuration commit:

```bash
REV=33d0737dc981895c696ef0a9044e7e1e7fda8226
IMAGE=finstream-ai-sre:rc-${REV:0:12}

git archive --format=tar "$REV" | docker build --build-arg VCS_REF="$REV" -f docker/ai-sre/Dockerfile -t "$IMAGE" -

kind load docker-image "$IMAGE" --name finstream
```

A rebuild is not guaranteed to produce a byte-identical image because
the base image tag and dependency artifacts are not fully digest-pinned.
Revalidate provenance and dependency security before deploying a rebuild.

The current deployment configuration and the original application
artifact intentionally have different Git revisions.

### 13.3 Release safeguards

For future deployments:

1. Verify exact current Git revision, image provenance, dependency lock and security gates.
2. Capture pre-rollout Deployment/Job/PVC state and validate that the worker is suspended.
3. Complete consistent SQLite backups and a restore rehearsal before risky changes.
4. Generate and validate a candidate manifest; confirm that the only intended Pod-template change is the image reference.
5. Load the immutable release tag into `kind`; validate OCI metadata in the node runtime.
6. Apply only the intended release manifest, watch rollout status, and verify Pod readiness, image ID, endpoints, database integrity and worker suspension.
7. Preserve release evidence and a documented rollback plan.

No step here requires merging the feature branch into `main` or enabling the manual worker.

## 14. Example incident investigation (illustrative)

**Scenario:** producer delivery-failure alert.

1. Read Prometheus delivery-failure and publishing metrics for an incident time window.
2. Check producer Deployment and Pod status, restarts, and recent events.
3. Collect bounded producer log evidence.
4. Check Kafka reachability and topic/consumer metadata through the approved diagnostic tool.
5. Compare the symptoms with approved producer and Kafka runbooks and relevant historical incidents.
6. Evaluate competing explanations such as producer configuration failure, shared Kafka outage, transient networking failure or a scrape-only problem.
7. Select the most evidence-supported allowed diagnosis, or abstain if observations are missing or contradictory.
8. Return traceable evidence references, uncertainties and safe *recommendations*; do not issue a model-driven restart.

A producer failure plus Kafka connection errors alone does not prove Kafka is down. A healthy broker and active processor may support a narrower producer-specific hypothesis. Recent deployments can be useful context if a change-correlation implementation has been verified, but temporal proximity alone is not causality.

## 15. Proposed human-approval and remediation architecture (future)

The original architecture included an ambitious approved-remediation lifecycle. It remains valuable as a **future design**, but it must not be conflated with today's guarded investigator.

```text
Validated investigation
       |
       v
Evidence-grounded recommendation
       |
       v
Structured action proposal (non-executable)
       |
       v
Authenticated human approval of exact action and target
       |
       v
Independent policy + authorization validation
       |
       v
Separate allow-listed remediation executor
       |
       v
Fresh deterministic recovery checks
       |
       +---- unsuccessful -> record failure / investigate further
       |
       +---- successful -> record verified recovery
```

### 15.1 Required controls before implementation

- Define a narrow initial action allow-list, such as a permitted restart of one named Deployment in the local `finstream` namespace.
- Record action, exact target, immutable proposal ID, evidence, approval identity, expiry and single-use authorization.
- Require authentication and authorization independent of the LLM and the webhook payload.
- Give the executor a separate minimal write-capable identity; do not expand investigator RBAC.
- Enforce deadline, idempotency, audit events, failure handling and replay prevention.
- Require explicit human consent before execution, with no arbitrary shell command pathway.
- Check application-level recovery using fresh metrics and workload evidence; an accepted Kubernetes mutation is not proof of recovery.
- Add deterministic and negative-path tests, fault injection, a rollback process and a safe local-cluster trial before activation.

No current API path named `/approve` or `/reject`, no approval persistence format and no remediation state machine should be described as implemented until verified against source and integration tests.

## 16. Fault scenarios and evaluation strategy

The original architectural scenarios remain useful **test plans**, subject to safe local execution and explicit cleanup:

| Scenario | Expected distinguishing evidence | Safety requirement |
| --- | --- | --- |
| Producer unavailable | Target down, missing replicas/publish activity | Restore original replica count |
| Processor unavailable | Processor target/throughput down | Restore processor and confirm consumption |
| Kafka dependency impaired | Multiple service connectivity symptoms | Do not damage broker PVC/data |
| PostgreSQL impaired | DB check and persistence/API failures | Preserve database volume and backup |
| Malformed input / DLQ activity | DLQ increases while processor remains healthy | Use synthetic transactions only |
| High API latency | Latency rises without necessarily losing availability | Revert any injected latency |
| Producer delivery failure | Delivery-failure metrics change | Differentiate app vs broker vs network issue |
| Deployment regression | Symptom begins after a controlled configuration change | Revert change; correlation alone is not proof |

Fault injection must never assume a production cluster is safe to disrupt. Results must record the exact environment, inputs, model/version, expected conclusion, evidence, abstention behavior, error causes and restoration checks. Avoid combining the 15-case trusted-RAG benchmark, 60-case grounding gate and 1,057 software tests into a single accuracy statistic: they test different things.

## 17. Limitations and non-goals

The system is **not** presently intended to provide unrestricted `kubectl`, shell, SQL or Kafka mutation; autonomous cluster administration; automatically approved remediations; generalized incident truth from historical similarity; production-banking data processing; or a general-purpose chatbot. It supplements rather than replaces Prometheus rules, Alertmanager, Grafana, health checks and human operational judgment.

Current evidence establishes a credible **local** engineering implementation and guarded release process. It does not establish high availability, multi-replica SQLite behavior, production cloud readiness, continuous incident handling, full recovery automation or proven root-cause accuracy outside the tested scenarios.

## 18. Engineering roadmap and release criteria

The prior draft’s `M10.1`–`M10.16` checklist was an early proposed ordering. Subsequent implementation proceeded through a more granular sequence covering retrieval, historical memory, deterministic and Qwen grounding evaluation, observability, runtime/worker safety, supply-chain controls, controlled release and documentation. Treat the evolving milestone map in verified project records as authoritative rather than reusing obsolete milestone-to-feature mappings.

### 18.1 Completed or demonstrably passed checkpoints

- Multi-source diagnostic modules and approved runbook retrieval.
- Historical SQLite incident memory and alert inbox storage.
- Local-model evaluation with grounded output/abstention gates.
- Observability and Kubernetes deployment health checks.
- Dedicated investigator and worker identities with bounded read permissions.
- Pinned audited release image and OCI source/revision metadata.
- Backups, SQLite integrity checks and restore rehearsal.
- Controlled local rollout, endpoint checks and retained evidence.
- CI integration with AI-SRE build/audit/smoke coverage.
- README and operational-status documentation improvements on the feature branch.
- Controlled main-branch integration through PR #5 on 16 December 2026.
- Exact source-tree and merge-parent verification.
- Successful independent merged-main CI run `49840818287`.

### 18.2 Further proof and work before calling the system complete

- Preserve the verified HTTP route inventory: GET /health, GET /metrics and conditional authenticated POST /internal/alerts. Swagger UI, ReDoc and OpenAPI are disabled.
- Preserve the recorded synthetic alert-ingestion and isolated worker E2E acceptance evidence; complete or explicitly scope out in-flight SIGTERM and durable lease recovery verification.
- Reconcile documentation against the actual implementation line by line, particularly any claims about Git diagnostics or approval/remediation.
- Resolve or document the remaining Starlette/httpx deprecation warning without unsafe package changes.
- Consider automated documentation validation, release provenance checks, and safe periodic backup integrity testing.
- Keep the detailed remediation proposal/approval/execution/recovery workflow future-scoped unless separately designed, implemented and tested.
- Preserve the completed integration review and its documented
  acceptance scope. Main-branch integration does not establish
  unrestricted production readiness or worker execution.

## 19. Definition of success

**Current investigator milestone:** A local incident can be investigated with bounded read-only diagnostics, relevant trusted runbooks and prior-incident context; model assistance yields validated, traceable conclusions or safe abstention; the service exposes health/metrics; persistent state survives controlled rollout; image provenance and backups are verified; and the manual worker remains under deliberate operator control.

**Future remediation milestone (not yet achieved):** A human explicitly authorizes one immutable, allow-listed action; an isolated executor performs only that action; fresh independent checks establish recovery; and the system records approval, mutation, verification and failure evidence without granting the model infrastructure mutation authority.

The project's defining feature is **evidence-grounded, observable and security-bounded operational reasoning**—not merely the presence of an LLM.
