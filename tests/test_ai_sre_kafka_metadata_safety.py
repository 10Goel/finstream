"""Regression tests for read-only Kafka metadata lookup."""

from types import SimpleNamespace

import pytest

from services.ai_sre_agent.tools.kafka import KafkaDiagnosticTool


class MetadataOnlyAdmin:
    """Admin double that accepts only unfiltered metadata requests."""

    def __init__(self, topics):
        self.topics = topics
        self.calls = []

    def list_topics(self, *, timeout):
        self.calls.append(timeout)

        return SimpleNamespace(topics=self.topics)


def test_missing_approved_topic_does_not_request_named_metadata():
    admin = MetadataOnlyAdmin(topics={})

    tool = KafkaDiagnosticTool(
        bootstrap_servers="kafka:9092",
        admin_client=admin,
    )

    evidence = tool.get_topic_metadata(
        incident_id="incident-missing-topic",
        topic="transactions.dlq",
    )

    assert evidence.metadata["exists"] is False
    assert evidence.metadata["topic"] == "transactions.dlq"
    assert evidence.metadata["partition_count"] == 0
    assert len(admin.calls) == 1
    assert 0 < admin.calls[0] <= 5


def test_existing_approved_topic_preserves_partition_metadata():
    partition = SimpleNamespace(
        leader=1,
        replicas=[1],
        isrs=[1],
    )

    topic = SimpleNamespace(
        error=None,
        partitions={0: partition},
    )

    admin = MetadataOnlyAdmin(
        topics={"transactions": topic},
    )

    tool = KafkaDiagnosticTool(
        bootstrap_servers="kafka:9092",
        admin_client=admin,
    )

    evidence = tool.get_topic_metadata(
        incident_id="incident-existing-topic",
        topic="transactions",
    )

    assert evidence.metadata["exists"] is True
    assert evidence.metadata["partition_count"] == 1
    assert evidence.metadata["replication_factor"] == 1
    assert evidence.metadata["healthy"] is True
    assert evidence.metadata["under_replicated_partitions"] == 0
    assert len(admin.calls) == 1


def test_unsupported_topic_is_rejected_before_metadata_request():
    admin = MetadataOnlyAdmin(topics={})

    tool = KafkaDiagnosticTool(
        bootstrap_servers="kafka:9092",
        admin_client=admin,
    )

    with pytest.raises(
        ValueError,
        match="Unsupported FinStream Kafka topic",
    ):
        tool.get_topic_metadata(
            incident_id="incident-unsupported-topic",
            topic="unauthorized-topic",
        )

    assert admin.calls == []
