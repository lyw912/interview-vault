import pytest

from job_intel.classification.technical_domains import (
    TECHNICAL_DOMAIN_VALUES,
    classify_technical_domains,
)

DISALLOWED_TARGET_DOMAIN_LABELS = {
    "AI Agent",
    "Go backend",
    "backend",
    "distributed systems",
    "github_evidence",
    "interview questions",
    "production debugging",
    "risk/performance",
    "system design",
}


def test_classify_backend_storage_and_mq_domains() -> None:
    domains = classify_technical_domains(
        "How would you keep cache and database consistent?",
        "Kafka backpressure and retry strategy for a distributed service.",
        "Redis cache penetration and transaction consistency.",
    )

    assert "cache" in domains
    assert "database" in domains
    assert "redis" in domains
    assert "message_queue" in domains
    assert "kafka" in domains
    assert "distributed_systems" in domains
    assert "consistency" in domains
    assert "transaction" in domains


def test_classify_agent_eval_and_tool_calling_domains() -> None:
    domains = classify_technical_domains(
        "Agent eval for failed tool calls with trace metrics.",
        "RAG retrieval quality and prompt injection safety.",
    )

    assert "ai_agent" in domains
    assert "agent_eval" in domains
    assert "tool_calling" in domains
    assert "rag" in domains
    assert "prompt_injection" in domains
    assert "observability" in domains
    assert "tracing" in domains
    assert "metrics" in domains


def test_classify_keeps_existing_domain_order_and_dedupes() -> None:
    domains = classify_technical_domains(
        "Redis cache consistency",
        existing=["ai_agent", "redis"],
    )

    assert domains[:2] == ["ai_agent", "redis"]
    assert domains.count("redis") == 1
    assert "cache" in domains


def test_disallowed_display_labels_are_not_canonical_domains() -> None:
    domains = classify_technical_domains(
        "AI Agent backend system design interview questions with production debugging",
    )

    assert DISALLOWED_TARGET_DOMAIN_LABELS.isdisjoint(domains)
    assert set(domains) <= TECHNICAL_DOMAIN_VALUES


def test_classify_rejects_unknown_existing_domains() -> None:
    with pytest.raises(ValueError, match="unknown technical domain"):
        classify_technical_domains("Redis cache", existing=["github_evidence"])
