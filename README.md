
# FinStream

**Real-Time Financial Transaction Monitoring, Anomaly Detection & AI-Assisted Site Reliability Engineering**

FinStream is a locally deployable, production-style engineering portfolio project combining real-time data processing, DevOps, Kubernetes observability, and guarded AI-assisted incident investigation.

The platform uses simulated financial transactions for learning, testing, and demonstrating engineering practices. It does not process real banking transactions.

## Architecture Overview

```text
Transaction Generator
        |
        v
   Apache Kafka
        |
        v
 Stream Processor
   |          |
   v          v
PostgreSQL   Dead-Letter Queue
   |
   v
 FastAPI REST API

Observability:
Prometheus + Grafana + Alertmanager

AI-SRE:
Alert Ingestion
      |
      v
Durable Alert Inbox
      |
      v
Guarded Investigation
      |
      +-- Kubernetes Diagnostics
      +-- Kafka Diagnostics
      +-- PostgreSQL Diagnostics
      +-- Prometheus Diagnostics
      +-- Kubernetes Logs
      |
      v
Runbook + Historical Incident Retrieval
      |
      v
LLM-Assisted Investigation
```

## Technology Stack

| Area | Technologies |
|------|--------------|
| Programming | Python, SQL |
| Streaming | Apache Kafka |
| Database | PostgreSQL, SQLite |
| API | FastAPI |
| Containers | Docker |
| Orchestration | Kubernetes (kind) |
| CI/CD | GitHub Actions |
| Metrics | Prometheus |
| Dashboards | Grafana |
| Alerting | Alertmanager |
| AI Runtime | Ollama |
| AI Model Evaluation | Qwen3 1.7B |
| Testing | pytest |
| Linting | Ruff |
| Dependency Security | pip-audit |

## Core Capabilities

### 1. Real-Time Transaction Processing

- Simulated financial transaction generation
- Kafka-based transaction ingestion
- Stream-processing consumer
- Rule-based anomaly detection
- Dead-letter queue for failed processing
- PostgreSQL persistence
- FastAPI endpoints for application access

### 2. DevOps and Platform Engineering

- Dockerized application services
- Kubernetes workload manifests
- Resource requests and limits
- Health and readiness checks
- Restricted container security contexts
- GitHub Actions CI
- Automated Python tests
- Container build verification

### 3. Observability

- Prometheus metrics collection
- Grafana dashboards
- Alertmanager integration
- Application and processing metrics
- AI-SRE investigation metrics

### 4. Guarded AI-SRE Investigation

FinStream includes an AI-assisted incident investigation subsystem.

Capabilities include:

- Read-only diagnostic tools
- Deterministic evidence collection
- Approved runbook retrieval
- Historical incident memory
- Evidence-grounded investigation
- Investigation deadlines and cancellation
- Durable SQLite alert inbox
- Leased alert processing
- Lease fencing and recovery protections
- Explicit bounded worker execution
- Restricted Kubernetes diagnostic permissions

AI-assisted investigation does not imply autonomous infrastructure remediation.

## AI-SRE Safety Model

The implementation emphasizes:

- Read-only Kubernetes diagnostics
- Restricted service-account permissions
- Bounded tool execution
- Incident-scoped evidence
- Controlled retrieval sources
- Cancellation and deadline handling
- Durable alert processing
- Human oversight

The manual alert-worker Kubernetes Job is suspended by default.

## Testing and Quality

The project includes automated checks for:

- Streaming and processing logic
- API functionality
- AI-SRE investigation behavior
- Retrieval and evidence consistency
- Worker lease handling
- Cancellation and deadline handling
- Security-sensitive code paths

The latest locally reported test run completed with:

**1,068 passing tests and one third-party deprecation warning.**

Additional validation includes Ruff, pip dependency compatibility checks, dependency vulnerability auditing, Docker image builds, and GitHub Actions CI.

## Local Deployment

FinStream is designed primarily for local development and demonstration.

The repository includes:

- `docker-compose.yml`
- Dockerfiles for individual services
- Kubernetes manifests under `kubernetes/`
- CI workflow under `.github/workflows/`

Deployment prerequisites and the intended execution sequence should be reviewed before starting the full platform.

The AI-SRE Kubernetes manifests reference the verified local release image `finstream-ai-sre:rc-33d0737dc981`. A fresh kind environment must load that image before applying these manifests. See the AI-SRE architecture and operational status documents for release provenance and safety boundaries.

## Project Structure

```text
finstream/
├── .github/workflows/
├── docker/
├── docs/
│   ├── ai-sre/
│   ├── evaluation/
│   └── runbooks/
├── kubernetes/
├── scripts/
├── services/
├── tests/
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## Documentation

- [Project Goals](docs/project-goals.md)
- [AI-SRE Architecture](docs/ai-sre/architecture.md)
- [AI-SRE Evaluation](docs/ai-sre-evaluation.md)
- [Operational Status](docs/ai-sre/operational-status.md)

## Engineering Scope

FinStream is a production-style portfolio project, not a claim of production deployment in a financial institution.

The primary goals are to demonstrate:

- Real-time event processing
- Cloud-native application deployment
- Platform observability
- Secure and bounded AI-assisted diagnostics
- Test-driven engineering practices
- Reproducible development workflows

## Current Status

Core platform implementation and local deployment have been demonstrated.

The initial local AI-SRE release has completed controlled workload alignment and scoped operational acceptance. The investigator runs the verified release image, while the manual alert worker remains suspended.

The AI-SRE subsystem was integrated into `main` through PR #5 on 16 December 2026. Feature, pull-request and merged-main CI all completed successfully.

The core platform is undergoing final release closure. The recruiter-facing FinStream Operations Center and portfolio presentation are the next development phase.
