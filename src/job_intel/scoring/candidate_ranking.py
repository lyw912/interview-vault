from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from job_intel.connectors.base import DiscoveryResult

DEFAULT_SINCE = datetime(2025, 1, 1, tzinfo=UTC)

INTERVIEW_TERMS = (
    "面经",
    "面试",
    "秋招",
    "春招",
    "校招",
    "实习",
    "一面",
    "二面",
    "三面",
    "终面",
    "挂经",
    "oc",
    "offer",
    "interview",
    "onsite",
    "phone screen",
    "system design",
)

TARGET_TERMS = (
    "ai agent",
    "agent",
    "rag",
    "大模型",
    "llm",
    "go",
    "golang",
    "后端",
    "backend",
    "风控",
    "risk",
    "分布式",
    "distributed",
    "缓存",
    "kafka",
    "redis",
    "pprof",
    "runtime",
)

NOISE_TERMS = (
    "训练营",
    "速成",
    "扫码",
    "领取资料",
    "付费社群",
    "课程",
    "优惠",
    "bootcamp",
    "course",
    "guaranteed offer",
)


@dataclass(frozen=True)
class CandidateRankingPolicy:
    since: datetime = DEFAULT_SINCE
    now: datetime | None = None
    target_terms: tuple[str, ...] = TARGET_TERMS
    interview_terms: tuple[str, ...] = INTERVIEW_TERMS
    noise_terms: tuple[str, ...] = NOISE_TERMS


@dataclass(frozen=True)
class CandidateSignals:
    published_at: datetime | None
    comment_count: int | None
    view_count: int | None
    vote_count: int | None
    favorite_count: int | None
    source_rank: int | None
    keyword_hits: tuple[str, ...]
    interview_hits: tuple[str, ...]
    noise_hits: tuple[str, ...]


@dataclass(frozen=True)
class RankedCandidate:
    result: DiscoveryResult
    signals: CandidateSignals
    rank_key: tuple[float, float, float, float, float, float]
    reasons: tuple[str, ...]


def rank_discovery_results(
    results: Sequence[DiscoveryResult],
    *,
    policy: CandidateRankingPolicy | None = None,
) -> list[RankedCandidate]:
    active_policy = policy or CandidateRankingPolicy()
    ranked = [
        rank_discovery_result(result, source_rank=index, policy=active_policy)
        for index, result in enumerate(results, start=1)
    ]
    return sorted(ranked, key=lambda item: item.rank_key, reverse=True)


def rank_discovery_result(
    result: DiscoveryResult,
    *,
    source_rank: int | None = None,
    policy: CandidateRankingPolicy | None = None,
) -> RankedCandidate:
    active_policy = policy or CandidateRankingPolicy()
    raw_payload = result.raw_payload or {}
    text = _combined_text(result)
    signals = CandidateSignals(
        published_at=_normalized_datetime(result.published_at),
        comment_count=_first_int(raw_payload, ("comment_count", "num_comments", "comments")),
        view_count=_first_int(raw_payload, ("view_count", "views")),
        vote_count=_first_int(
            raw_payload,
            ("vote_count", "voteup_count", "upvote_count", "points", "digg_count", "stars"),
        ),
        favorite_count=_first_int(raw_payload, ("favorite_count", "bookmark_count", "favorites")),
        source_rank=source_rank,
        keyword_hits=_hits(text, active_policy.target_terms),
        interview_hits=_hits(text, active_policy.interview_terms),
        noise_hits=_hits(text, active_policy.noise_terms),
    )
    freshness = _freshness_component(signals.published_at, active_policy)
    engagement = _engagement_component(signals)
    relevance = _relevance_component(signals)
    noise_penalty = _noise_penalty(signals)
    source_rank_component = _source_rank_component(source_rank)
    rank_key = (
        freshness - noise_penalty,
        relevance,
        engagement,
        source_rank_component,
        _timestamp_component(signals.published_at),
        -float(source_rank or 10_000),
    )
    return RankedCandidate(
        result=result,
        signals=signals,
        rank_key=rank_key,
        reasons=_ranking_reasons(signals, active_policy, freshness, engagement, noise_penalty),
    )


def _combined_text(result: DiscoveryResult) -> str:
    values = [result.title, result.snippet, result.author or ""]
    raw_payload = result.raw_payload or {}
    for key in ("company", "role", "stage", "item_type", "blog_name"):
        value = raw_payload.get(key)
        if isinstance(value, str):
            values.append(value)
    for key in ("tags", "categories"):
        value = raw_payload.get(key)
        if isinstance(value, list):
            values.extend(str(item) for item in value)
    return " ".join(values).lower()


def _hits(text: str, terms: Iterable[str]) -> tuple[str, ...]:
    hits: list[str] = []
    for term in terms:
        normalized = term.lower()
        if re.search(rf"(?<![a-z0-9]){re.escape(normalized)}(?![a-z0-9])", text) or (
            not normalized.isascii() and normalized in text
        ):
            hits.append(term)
    return tuple(dict.fromkeys(hits))


def _first_int(payload: dict[str, object], keys: Sequence[str]) -> int | None:
    for key in keys:
        value = payload.get(key)
        if value is None or not isinstance(value, int | str | float):
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None


def _normalized_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _freshness_component(value: datetime | None, policy: CandidateRankingPolicy) -> float:
    if value is None:
        return 0.0
    if value >= policy.since:
        return 3.0
    now = policy.now or datetime.now(UTC)
    age_days = max((now - value).days, 0)
    if age_days <= 730:
        return 1.0
    return -1.0


def _engagement_component(signals: CandidateSignals) -> float:
    comment = _log_signal(signals.comment_count, weight=1.8)
    vote = _log_signal(signals.vote_count, weight=1.2)
    view = _log_signal(signals.view_count, weight=0.6)
    favorite = _log_signal(signals.favorite_count, weight=1.0)
    return comment + vote + view + favorite


def _log_signal(value: int | None, *, weight: float) -> float:
    if value is None or value <= 0:
        return 0.0
    return math.log1p(value) * weight


def _relevance_component(signals: CandidateSignals) -> float:
    return len(signals.keyword_hits) + (len(signals.interview_hits) * 1.5)


def _noise_penalty(signals: CandidateSignals) -> float:
    return 4.0 if signals.noise_hits else 0.0


def _source_rank_component(source_rank: int | None) -> float:
    if source_rank is None:
        return 0.0
    return 1.0 / max(source_rank, 1)


def _timestamp_component(value: datetime | None) -> float:
    return value.timestamp() if value is not None else 0.0


def _ranking_reasons(
    signals: CandidateSignals,
    policy: CandidateRankingPolicy,
    freshness: float,
    engagement: float,
    noise_penalty: float,
) -> tuple[str, ...]:
    reasons: list[str] = []
    if signals.published_at is None:
        reasons.append("missing publish time")
    elif signals.published_at >= policy.since:
        reasons.append(f"fresh since {policy.since.date().isoformat()}")
    elif freshness < 0:
        reasons.append("older than default freshness window")
    if signals.interview_hits:
        reasons.append(f"interview/prep hits: {', '.join(signals.interview_hits)}")
    if signals.keyword_hits:
        reasons.append(f"target-domain hits: {', '.join(signals.keyword_hits)}")
    if engagement > 0:
        parts = []
        if signals.comment_count:
            parts.append(f"{signals.comment_count} comments")
        if signals.vote_count:
            parts.append(f"{signals.vote_count} votes/points")
        if signals.view_count:
            parts.append(f"{signals.view_count} views")
        if signals.favorite_count:
            parts.append(f"{signals.favorite_count} favorites")
        reasons.append(f"engagement: {', '.join(parts)}")
    if noise_penalty > 0:
        reasons.append(f"noise hits: {', '.join(signals.noise_hits)}")
    return tuple(reasons or ("no strong ranking signal",))
