from datetime import datetime
from pathlib import Path

import yaml
from pydantic import BaseModel, Field
from sqlmodel import Session

from job_intel.db.models import (
    CalibrationSession,
    CalibrationSessionStatus,
    Confidence,
    FeedbackRule,
    FeedbackRuleScope,
    FeedbackRuleStatus,
    FeedbackRuleType,
    PreferenceEvent,
    PreferenceEventType,
    content_sha256,
    utc_now,
)


class CalibrationBatchItem(BaseModel):
    candidate_id: str
    title: str
    source: str
    url: str
    snippet: str
    current_rating: dict[str, str]
    proposed_question: str
    recommended_answer: str


class CalibrationBatch(BaseModel):
    id: str
    topic: str
    reason: str
    created_at: str
    items: list[CalibrationBatchItem] = Field(min_length=1)


class RuleProposal(BaseModel):
    rule_type: FeedbackRuleType
    scope: FeedbackRuleScope
    condition: str
    action: str
    status: FeedbackRuleStatus = FeedbackRuleStatus.PROPOSED


class CalibrationDecision(BaseModel):
    candidate_id: str
    user_decision: str
    reason: str
    rule_proposal: RuleProposal


class CalibrationDecisionFile(BaseModel):
    batch_id: str
    decisions: list[CalibrationDecision] = Field(min_length=1)


def _safe_slug(value: str) -> str:
    allowed = []
    for char in value.lower():
        if char.isalnum():
            allowed.append(char)
        elif char in {" ", "-", "_"}:
            allowed.append("-")
    slug = "".join(allowed).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug or "calibration"


def export_calibration_batch(
    *,
    batches_dir: Path,
    topic: str,
    reason: str,
    items: list[CalibrationBatchItem],
    now: datetime | None = None,
) -> Path:
    created_at = now or utc_now()
    batch_id = f"{created_at:%Y%m%d-%H%M}-{_safe_slug(topic)}"
    batch = CalibrationBatch(
        id=batch_id,
        topic=topic,
        reason=reason,
        created_at=created_at.isoformat(),
        items=items,
    )
    batches_dir.mkdir(parents=True, exist_ok=True)
    path = batches_dir / f"{batch_id}.yaml"
    path.write_text(
        yaml.safe_dump(batch.model_dump(mode="json"), allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return path


def load_calibration_batch(path: Path) -> CalibrationBatch:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return CalibrationBatch.model_validate(raw)


def load_decision_file(path: Path) -> CalibrationDecisionFile:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return CalibrationDecisionFile.model_validate(raw)


def import_decision_file(
    session: Session,
    *,
    decision_path: Path,
    batch_path: Path | None = None,
) -> list[FeedbackRule]:
    decision_file = load_decision_file(decision_path)
    calibration_session = session.get(CalibrationSession, decision_file.batch_id)
    if calibration_session is None:
        calibration_session = CalibrationSession(
            id=decision_file.batch_id,
            topic=decision_file.batch_id,
            reason="Imported calibration decision file",
            batch_path=str(batch_path) if batch_path is not None else "",
            decision_path=str(decision_path),
            status=CalibrationSessionStatus.IMPORTED,
            imported_at=utc_now(),
        )
    else:
        calibration_session.decision_path = str(decision_path)
        calibration_session.status = CalibrationSessionStatus.IMPORTED
        calibration_session.imported_at = utc_now()
    session.add(calibration_session)

    feedback_rules: list[FeedbackRule] = []
    for decision in decision_file.decisions:
        proposal = decision.rule_proposal
        rule_id = content_sha256(
            f"{decision_file.batch_id}:{decision.candidate_id}:{proposal.condition}".encode()
        )
        rule = session.get(FeedbackRule, rule_id)
        if rule is None:
            rule = FeedbackRule(
                id=rule_id,
                rule_type=proposal.rule_type,
                scope=proposal.scope,
                condition=proposal.condition,
                action=proposal.action,
                confidence=Confidence.LOW,
                status=proposal.status,
                examples_json=f'["{decision.candidate_id}"]',
                created_from_feedback_id=decision.candidate_id,
                min_supporting_examples=2,
            )
        session.add(rule)
        event_id = content_sha256(
            f"{decision_file.batch_id}:{decision.candidate_id}:{decision.user_decision}".encode()
        )
        event = PreferenceEvent(
            id=event_id,
            calibration_session_id=calibration_session.id,
            item_id=decision.candidate_id,
            event_type=PreferenceEventType.CREATE_RULE,
            before_json="{}",
            after_json=proposal.model_dump_json(),
            user_reason=decision.reason,
        )
        session.merge(event)
        feedback_rules.append(rule)

    session.commit()
    for rule in feedback_rules:
        session.refresh(rule)
    return feedback_rules
