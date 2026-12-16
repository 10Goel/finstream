"""Production dependency construction for FinStream AI-SRE."""

from __future__ import annotations

import os
from pathlib import Path

from kubernetes import client, config
from services.ai_sre_agent.alert_inbox import SQLiteAlertInbox
from services.ai_sre_agent.alert_storage import (
    resolve_alert_inbox_path,
)
from services.ai_sre_agent.composition import (
    AiSreRuntimeComponents,
    compose_ai_sre_runtime,
)
from services.ai_sre_agent.investigation.evidence_collector import (
    EvidenceCollector,
)
from services.ai_sre_agent.memory import (
    DeterministicIncidentMemoryRetriever,
    SQLiteIncidentMemoryStore,
)
from services.ai_sre_agent.reasoning.ollama import (
    OllamaModelProvider,
)
from services.ai_sre_agent.reasoning.selector import (
    CandidateSelectionResponse,
)
from services.ai_sre_agent.retrieval import (
    DeterministicRunbookRetriever,
    RunbookCatalog,
)
from services.ai_sre_agent.tools.kafka import (
    KafkaDiagnosticTool,
)
from services.ai_sre_agent.tools.kubernetes import (
    KubernetesDiagnosticTool,
)
from services.ai_sre_agent.tools.logs import (
    LogInvestigationTool,
)
from services.ai_sre_agent.tools.postgres import (
    PostgresDiagnosticTool,
)
from services.ai_sre_agent.tools.prometheus import (
    PrometheusDiagnosticTool,
)


def _required_setting(name: str) -> str:
    value = os.getenv(name, "").strip()

    if not value:
        raise ValueError(f"Required AI-SRE configuration missing: {name}")

    return value


def create_production_alert_inbox() -> SQLiteAlertInbox:
    """Construct the dedicated durable alert inbox.

    Missing or unsafe configuration must fail closed.
    No historical memory database is modified here.
    """
    path = resolve_alert_inbox_path()
    return SQLiteAlertInbox(path)


def create_production_runtime() -> AiSreRuntimeComponents:
    """Compose one explicitly configured guarded runtime."""

    repository_root = Path(_required_setting("FINSTREAM_REPOSITORY_ROOT")).resolve(
        strict=True
    )

    memory_path = Path(_required_setting("FINSTREAM_AI_SRE_MEMORY_DB"))

    if not memory_path.is_absolute():
        raise ValueError("FINSTREAM_AI_SRE_MEMORY_DB must be absolute.")

    if not memory_path.parent.is_dir():
        raise ValueError("AI-SRE memory database directory does not exist.")

    namespace = _required_setting("FINSTREAM_KUBERNETES_NAMESPACE")

    bootstrap_servers = _required_setting("FINSTREAM_KAFKA_BOOTSTRAP_SERVERS")

    prometheus_url = _required_setting("FINSTREAM_PROMETHEUS_URL")

    ollama_url = _required_setting("FINSTREAM_OLLAMA_URL")

    # Validate required dedicated credentials before
    # initializing external clients.
    _required_setting("AI_SRE_POSTGRES_USER")
    _required_setting("AI_SRE_POSTGRES_PASSWORD")

    # Fail closed if dedicated durable inbox storage is invalid.
    alert_inbox = create_production_alert_inbox()

    webhook_token = os.getenv("FINSTREAM_AI_SRE_WEBHOOK_TOKEN", "").strip()

    if webhook_token and len(webhook_token) < 32:
        raise ValueError("AI-SRE webhook token is too short.")

    # Production explicitly uses the pod's service account.
    # No fallback to an administrator's local kubeconfig.
    config.load_incluster_config()

    core_api = client.CoreV1Api()
    apps_api = client.AppsV1Api()

    collector = EvidenceCollector(
        prometheus=PrometheusDiagnosticTool(
            base_url=prometheus_url,
        ),
        kubernetes=KubernetesDiagnosticTool(
            core_api,
            apps_api,
            namespace=namespace,
        ),
        logs=LogInvestigationTool(
            core_api,
            namespace=namespace,
        ),
        kafka=KafkaDiagnosticTool(
            bootstrap_servers,
        ),
        postgres=PostgresDiagnosticTool.from_environment(),
    )

    catalog = RunbookCatalog.load(
        repository_root=repository_root,
    )

    runbooks = DeterministicRunbookRetriever(
        catalog=catalog,
    )

    store = SQLiteIncidentMemoryStore(memory_path)

    history = DeterministicIncidentMemoryRetriever(
        store=store,
    )

    provider = OllamaModelProvider(
        base_url=ollama_url,
        model="qwen3:1.7b",
        timeout_seconds=300.0,
        context_length=4096,
        seed=42,
        keep_alive="5m",
        response_schema=(CandidateSelectionResponse.model_json_schema()),
    )

    return compose_ai_sre_runtime(
        collector=collector,
        provider=provider,
        runbook_retriever=runbooks,
        incident_memory_retriever=history,
        alert_inbox=alert_inbox,
        alert_webhook_token=webhook_token or None,
    )


def create_production_app():
    """Create the fully composed production FastAPI app."""
    return create_production_runtime().app
