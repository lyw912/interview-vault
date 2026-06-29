import pytest
from pydantic import ValidationError

from job_intel.db.models import CandidateNextAction, Confidence, Level, PriorityTier, ReviewState
from job_intel.scoring.rating import (
    Judgment,
    RatingBundle,
    derive_priority,
    rating_bundle_from_json,
)


def judgment(level: Level, reason: str = "fixture") -> Judgment:
    return Judgment(
        level=level,
        reason=reason,
        evidence_spans=["evidence"],
        confidence=Confidence.MEDIUM,
        review_state=ReviewState.AUTO,
    )


def bundle(**overrides: Judgment) -> RatingBundle:
    values = {
        "relevance": judgment(Level.MEDIUM),
        "evidence_quality": judgment(Level.MEDIUM),
        "interview_value": judgment(Level.LOW),
        "learning_value": judgment(Level.MEDIUM),
        "work_value": judgment(Level.LOW),
        "technical_depth": judgment(Level.LOW),
        "freshness": judgment(Level.MEDIUM),
        "expansion_value": judgment(Level.LOW),
        "noise_risk": judgment(Level.LOW),
    }
    values.update(overrides)
    return RatingBundle(**values)


def test_judgment_requires_evidence_spans() -> None:
    with pytest.raises(ValidationError):
        Judgment(
            level=Level.HIGH,
            reason="missing evidence",
            evidence_spans=[],
            confidence=Confidence.MEDIUM,
        )


def test_high_noise_without_evidence_is_p4_skip() -> None:
    decision = derive_priority(
        bundle(
            noise_risk=judgment(Level.HIGH, "training ad"),
            evidence_quality=judgment(Level.MEDIUM),
        )
    )

    assert decision.priority_tier == PriorityTier.P4
    assert decision.next_action == CandidateNextAction.SKIP
    assert decision.create_expansion_task is False


def test_critical_interview_with_high_evidence_is_at_least_p1() -> None:
    decision = derive_priority(
        bundle(
            interview_value=judgment(Level.CRITICAL, "direct interview question chain"),
            evidence_quality=judgment(Level.HIGH, "first hand report"),
        )
    )

    assert decision.priority_tier == PriorityTier.P1
    assert decision.next_action == CandidateNextAction.FETCH


def test_high_expansion_and_depth_creates_expansion_task() -> None:
    decision = derive_priority(
        bundle(
            relevance=judgment(Level.HIGH),
            evidence_quality=judgment(Level.HIGH),
            work_value=judgment(Level.HIGH),
            technical_depth=judgment(Level.HIGH, "maintainer workaround"),
            expansion_value=judgment(Level.HIGH, "links issue and PR"),
        )
    )

    assert decision.priority_tier == PriorityTier.P0
    assert decision.next_action == CandidateNextAction.EXPAND
    assert decision.create_expansion_task is True


def test_medium_signal_is_p2_archive_only() -> None:
    decision = derive_priority(bundle())

    assert decision.priority_tier == PriorityTier.P2
    assert decision.next_action == CandidateNextAction.ARCHIVE_ONLY


def test_rating_bundle_json_round_trip() -> None:
    original = bundle(relevance=judgment(Level.HIGH))

    restored = rating_bundle_from_json(original.model_dump_json())

    assert restored.relevance.level == Level.HIGH
