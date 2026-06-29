import json
from enum import StrEnum

from pydantic import BaseModel, Field

from job_intel.db.models import CandidateNextAction, Confidence, Level, PriorityTier, ReviewState


class RatingDimension(StrEnum):
    RELEVANCE = "relevance"
    EVIDENCE_QUALITY = "evidence_quality"
    INTERVIEW_VALUE = "interview_value"
    LEARNING_VALUE = "learning_value"
    WORK_VALUE = "work_value"
    TECHNICAL_DEPTH = "technical_depth"
    FRESHNESS = "freshness"
    EXPANSION_VALUE = "expansion_value"
    NOISE_RISK = "noise_risk"


class Judgment(BaseModel):
    level: Level
    reason: str
    evidence_spans: list[str] = Field(min_length=1)
    confidence: Confidence
    review_state: ReviewState = ReviewState.AUTO


class RatingBundle(BaseModel):
    relevance: Judgment
    evidence_quality: Judgment
    interview_value: Judgment
    learning_value: Judgment
    work_value: Judgment
    technical_depth: Judgment
    freshness: Judgment
    expansion_value: Judgment
    noise_risk: Judgment


class PriorityDecision(BaseModel):
    priority_tier: PriorityTier
    next_action: CandidateNextAction
    reasons: list[str] = Field(min_length=1)
    create_expansion_task: bool = False


def _at_least(level: Level, minimum: Level) -> bool:
    order = {
        Level.NONE: 0,
        Level.LOW: 1,
        Level.MEDIUM: 2,
        Level.HIGH: 3,
        Level.CRITICAL: 4,
    }
    return order[level] >= order[minimum]


def derive_priority(bundle: RatingBundle) -> PriorityDecision:
    if _at_least(bundle.noise_risk.level, Level.HIGH) and not _at_least(
        bundle.evidence_quality.level,
        Level.HIGH,
    ):
        return PriorityDecision(
            priority_tier=PriorityTier.P4,
            next_action=CandidateNextAction.SKIP,
            reasons=["high noise_risk without high evidence_quality"],
        )

    if bundle.interview_value.level == Level.CRITICAL and _at_least(
        bundle.evidence_quality.level,
        Level.HIGH,
    ):
        return PriorityDecision(
            priority_tier=PriorityTier.P1,
            next_action=CandidateNextAction.FETCH,
            reasons=["critical interview_value with high evidence_quality"],
        )

    if _at_least(bundle.expansion_value.level, Level.HIGH) and _at_least(
        bundle.technical_depth.level,
        Level.HIGH,
    ):
        tier = (
            PriorityTier.P0
            if _at_least(bundle.relevance.level, Level.HIGH)
            and _at_least(bundle.evidence_quality.level, Level.HIGH)
            and _at_least(bundle.work_value.level, Level.HIGH)
            else PriorityTier.P1
        )
        return PriorityDecision(
            priority_tier=tier,
            next_action=CandidateNextAction.EXPAND,
            reasons=["high expansion_value with high technical_depth"],
            create_expansion_task=True,
        )

    if _at_least(bundle.relevance.level, Level.HIGH) and (
        _at_least(bundle.learning_value.level, Level.HIGH)
        or _at_least(bundle.work_value.level, Level.HIGH)
    ):
        return PriorityDecision(
            priority_tier=PriorityTier.P1,
            next_action=CandidateNextAction.FETCH,
            reasons=["high relevance with high learning/work value"],
        )

    if _at_least(bundle.relevance.level, Level.MEDIUM) or _at_least(
        bundle.learning_value.level,
        Level.MEDIUM,
    ):
        return PriorityDecision(
            priority_tier=PriorityTier.P2,
            next_action=CandidateNextAction.ARCHIVE_ONLY,
            reasons=["medium useful signal"],
        )

    return PriorityDecision(
        priority_tier=PriorityTier.P3,
        next_action=CandidateNextAction.SKIP,
        reasons=["metadata-only signal"],
    )


def rating_bundle_to_json(bundle: RatingBundle) -> str:
    return bundle.model_dump_json()


def rating_bundle_from_json(payload: str) -> RatingBundle:
    return RatingBundle.model_validate(json.loads(payload))
