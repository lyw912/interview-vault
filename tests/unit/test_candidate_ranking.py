from datetime import UTC, datetime

from job_intel.connectors.base import DiscoveryResult
from job_intel.scoring.candidate_ranking import (
    CandidateRankingPolicy,
    rank_discovery_results,
)


def test_rank_discovery_results_prefers_recent_interview_with_engagement() -> None:
    old_popular = DiscoveryResult(
        source_id="zhihu",
        title="字节后端面经 2023",
        canonical_url="https://example.com/old",
        snippet="Go 后端 面试",
        published_at=datetime(2023, 8, 1, tzinfo=UTC),
        raw_payload={"comment_count": 80, "view_count": 20_000, "vote_count": 300},
    )
    recent_interview = DiscoveryResult(
        source_id="nowcoder",
        title="字节后端一面二面面经",
        canonical_url="https://example.com/recent",
        snippet="Go GC Redis 风控链路",
        published_at=datetime(2025, 9, 20, tzinfo=UTC),
        raw_payload={"comment_count": 18, "view_count": 3200},
    )

    ranked = rank_discovery_results(
        [old_popular, recent_interview],
        policy=CandidateRankingPolicy(now=datetime(2026, 1, 1, tzinfo=UTC)),
    )

    assert ranked[0].result.canonical_url == "https://example.com/recent"
    assert "fresh since 2025-01-01" in ranked[0].reasons
    assert any("interview/prep hits" in reason for reason in ranked[0].reasons)


def test_rank_discovery_results_uses_cross_platform_engagement_aliases() -> None:
    hn_item = DiscoveryResult(
        source_id="hn_algolia",
        title="Ask HN: What breaks in production RAG systems?",
        canonical_url="https://news.ycombinator.com/item?id=1",
        snippet="Agent eval and retrieval drift",
        published_at=datetime(2025, 1, 5, tzinfo=UTC),
        raw_payload={"points": 128, "num_comments": 67},
    )
    github_item = DiscoveryResult(
        source_id="github",
        title="Tool calling retries lose trace context",
        canonical_url="https://github.com/langchain-ai/langgraph/issues/321",
        snippet="production debugging hard",
        published_at=datetime(2025, 1, 5, tzinfo=UTC),
        raw_payload={"comment_count": 7},
    )

    ranked = rank_discovery_results([github_item, hn_item])

    assert ranked[0].result.source_id == "hn_algolia"
    assert ranked[0].signals.comment_count == 67
    assert ranked[0].signals.vote_count == 128
    assert any("engagement:" in reason for reason in ranked[0].reasons)


def test_rank_discovery_results_demotes_noise_even_when_recent() -> None:
    noise = DiscoveryResult(
        source_id="cnblogs",
        title="Java 八股速成训练营",
        canonical_url="https://example.com/noise",
        snippet="扫码领取资料，课程限时优惠",
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        raw_payload={"comment_count": 30, "view_count": 10_000},
    )
    useful = DiscoveryResult(
        source_id="leetcode_discuss",
        title="TikTok Backend Interview Experience",
        canonical_url="https://example.com/useful",
        snippet="system design interview and Kafka backpressure",
        published_at=datetime(2025, 6, 1, tzinfo=UTC),
        raw_payload={"comment_count": 12, "view_count": 4200},
    )

    ranked = rank_discovery_results([noise, useful])

    assert ranked[0].result.canonical_url == "https://example.com/useful"
    assert ranked[1].signals.noise_hits
    assert any("noise hits" in reason for reason in ranked[1].reasons)
