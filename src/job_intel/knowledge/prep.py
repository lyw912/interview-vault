import json
from dataclasses import dataclass

from sqlmodel import Session

from job_intel.db.models import (
    Confidence,
    InterviewDepthLevel,
    InterviewQuestionMap,
    Level,
    PrepGap,
    PrepGapStatus,
    PrepGapType,
    PrepTask,
    PrepTaskStatus,
    PrepTaskType,
    PriorityTier,
    TargetProfile,
    content_sha256,
)


def _json_dump(values: list[str]) -> str:
    return json.dumps(values, ensure_ascii=False)


@dataclass(frozen=True)
class PrepOutcomeBundle:
    target_profile: TargetProfile
    prep_gap: PrepGap
    prep_task: PrepTask
    question_map: InterviewQuestionMap | None = None


def create_target_profile(
    session: Session,
    *,
    profile_id: str,
    name: str,
    target_roles: list[str],
    target_companies: list[str],
    target_domains: list[str],
    priority_question_domains: list[str],
    excluded_domains: list[str] | None = None,
) -> TargetProfile:
    existing = session.get(TargetProfile, profile_id)
    if existing is not None:
        existing.name = name
        existing.target_roles_json = _json_dump(target_roles)
        existing.target_companies_json = _json_dump(target_companies)
        existing.target_domains_json = _json_dump(target_domains)
        existing.priority_question_domains_json = _json_dump(priority_question_domains)
        existing.excluded_domains_json = _json_dump(excluded_domains or [])
        session.add(existing)
        session.commit()
        session.refresh(existing)
        return existing

    profile = TargetProfile(
        id=profile_id,
        name=name,
        target_roles_json=_json_dump(target_roles),
        target_companies_json=_json_dump(target_companies),
        target_domains_json=_json_dump(target_domains),
        priority_question_domains_json=_json_dump(priority_question_domains),
        excluded_domains_json=_json_dump(excluded_domains or []),
        active=True,
    )
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile


def create_prep_gap(
    session: Session,
    *,
    target_profile_id: str,
    gap_type: PrepGapType,
    title: str,
    evidence_refs: list[str],
    severity: Level,
    confidence: Confidence,
) -> PrepGap:
    if not evidence_refs:
        msg = "prep_gap requires at least one evidence_ref"
        raise ValueError(msg)

    gap_id = content_sha256(f"{target_profile_id}:{gap_type}:{title}".encode())
    existing = session.get(PrepGap, gap_id)
    if existing is not None:
        return existing

    gap = PrepGap(
        id=gap_id,
        target_profile_id=target_profile_id,
        gap_type=gap_type,
        title=title,
        evidence_refs_json=_json_dump(evidence_refs),
        severity=severity,
        confidence=confidence,
        status=PrepGapStatus.OPEN,
    )
    session.add(gap)
    session.commit()
    session.refresh(gap)
    return gap


def create_prep_task(
    session: Session,
    *,
    gap_id: str | None,
    source_item_id: str | None,
    task_type: PrepTaskType,
    title: str,
    expected_output: str,
    priority_tier: PriorityTier,
) -> PrepTask:
    task_id = content_sha256(f"{gap_id}:{source_item_id}:{task_type}:{title}".encode())
    existing = session.get(PrepTask, task_id)
    if existing is not None:
        return existing

    task = PrepTask(
        id=task_id,
        gap_id=gap_id,
        source_item_id=source_item_id,
        task_type=task_type,
        title=title,
        expected_output=expected_output,
        priority_tier=priority_tier,
        status=PrepTaskStatus.PENDING,
    )
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def create_interview_question_map(
    session: Session,
    *,
    topic: str,
    root_question: str,
    evidence_refs: list[str],
    followups: list[str] | None = None,
    company: str | None = None,
    role: str | None = None,
    depth_level: InterviewDepthLevel = InterviewDepthLevel.APPLICATION,
    related_prep_tasks: list[str] | None = None,
) -> InterviewQuestionMap:
    if not evidence_refs:
        msg = "interview_question_map requires at least one evidence_ref"
        raise ValueError(msg)

    question_map_id = content_sha256(f"{company}:{role}:{topic}:{root_question}".encode())
    existing = session.get(InterviewQuestionMap, question_map_id)
    if existing is not None:
        return existing

    question_map = InterviewQuestionMap(
        id=question_map_id,
        company=company,
        role=role,
        topic=topic,
        root_question=root_question,
        followups_json=_json_dump(followups or []),
        depth_level=depth_level,
        evidence_refs_json=_json_dump(evidence_refs),
        related_prep_tasks_json=_json_dump(related_prep_tasks or []),
    )
    session.add(question_map)
    session.commit()
    session.refresh(question_map)
    return question_map


def create_minimal_prep_outcome(
    session: Session,
    *,
    target_profile: TargetProfile,
    source_item_id: str,
    evidence_ref: str,
    gap_title: str,
    task_title: str,
    expected_output: str,
    question_topic: str | None = None,
    root_question: str | None = None,
) -> PrepOutcomeBundle:
    gap = create_prep_gap(
        session,
        target_profile_id=target_profile.id,
        gap_type=PrepGapType.KNOWLEDGE,
        title=gap_title,
        evidence_refs=[evidence_ref],
        severity=Level.HIGH,
        confidence=Confidence.MEDIUM,
    )
    task = create_prep_task(
        session,
        gap_id=gap.id,
        source_item_id=source_item_id,
        task_type=PrepTaskType.READ,
        title=task_title,
        expected_output=expected_output,
        priority_tier=PriorityTier.P1,
    )
    question_map = None
    if question_topic is not None and root_question is not None:
        question_map = create_interview_question_map(
            session,
            topic=question_topic,
            root_question=root_question,
            evidence_refs=[evidence_ref],
            related_prep_tasks=[task.id],
        )
    return PrepOutcomeBundle(
        target_profile=target_profile,
        prep_gap=gap,
        prep_task=task,
        question_map=question_map,
    )
