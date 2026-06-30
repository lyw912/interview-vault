from dataclasses import dataclass

from sqlmodel import Session

from job_intel.classification.technical_domains import classify_technical_domains
from job_intel.db.models import (
    InterviewDepthLevel,
    InterviewQuestionMap,
    PrepGap,
    PrepTask,
    TargetProfile,
)
from job_intel.extraction.leetcode_discuss_detail import LeetCodeDiscussDetailExtraction
from job_intel.knowledge.prep import (
    create_interview_question_map,
    create_minimal_prep_outcome,
    create_target_profile,
)

DEFAULT_LEETCODE_DISCUSS_TARGET_PROFILE_ID = "profile-leetcode-discuss-interview-prep"


@dataclass(frozen=True)
class LeetCodeDiscussQuestionOutcome:
    target_profile: TargetProfile
    prep_gap: PrepGap | None
    prep_task: PrepTask | None
    question_maps: list[InterviewQuestionMap]


def create_leetcode_discuss_question_outcomes(
    session: Session,
    *,
    detail: LeetCodeDiscussDetailExtraction,
    source_item_id: str,
    evidence_prefix: str,
) -> LeetCodeDiscussQuestionOutcome:
    profile = create_target_profile(
        session,
        profile_id=DEFAULT_LEETCODE_DISCUSS_TARGET_PROFILE_ID,
        name="LeetCode Discuss interview prep",
        target_roles=["AI application engineer", "Go backend engineer", "backend engineer"],
        target_companies=["ByteDance", "TikTok Shop", "OpenAI"],
        target_domains=_target_domains(detail),
        priority_question_domains=[
            "Interview question breadth",
            "Company/role question map",
            "System design and behavioral rounds",
        ],
    )

    rounds_with_questions = [round_item for round_item in detail.rounds if round_item.questions]
    if not rounds_with_questions:
        return LeetCodeDiscussQuestionOutcome(
            target_profile=profile,
            prep_gap=None,
            prep_task=None,
            question_maps=[],
        )

    first_evidence_ref = f"{evidence_prefix}#round-1"
    minimal = create_minimal_prep_outcome(
        session,
        target_profile=profile,
        source_item_id=source_item_id,
        evidence_ref=first_evidence_ref,
        gap_title=_gap_title(detail),
        task_title=_task_title(detail),
        expected_output=_expected_output(detail),
    )

    question_maps: list[InterviewQuestionMap] = []
    for index, round_item in enumerate(rounds_with_questions, start=1):
        evidence_ref = f"{evidence_prefix}#round-{index}"
        question_map = create_interview_question_map(
            session,
            topic=_topic(detail, round_item.name),
            root_question=round_item.questions[0],
            followups=round_item.questions[1:],
            company=detail.company,
            role=detail.role,
            depth_level=_depth_level(round_item.name, round_item.questions),
            evidence_refs=[evidence_ref],
            related_prep_tasks=[minimal.prep_task.id],
        )
        question_maps.append(question_map)

    return LeetCodeDiscussQuestionOutcome(
        target_profile=profile,
        prep_gap=minimal.prep_gap,
        prep_task=minimal.prep_task,
        question_maps=question_maps,
    )


def _gap_title(detail: LeetCodeDiscussDetailExtraction) -> str:
    return f"Extract LeetCode Discuss interview question map for {_company_role(detail)}"


def _task_title(detail: LeetCodeDiscussDetailExtraction) -> str:
    return f"Summarize LeetCode Discuss rounds and follow-ups from {_company_role(detail)}"


def _expected_output(detail: LeetCodeDiscussDetailExtraction) -> str:
    return (
        "A round-by-round English interview question map with root questions, follow-ups, "
        f"tested skills, and prep actions for {_company_role(detail)}."
    )


def _topic(detail: LeetCodeDiscussDetailExtraction, round_name: str) -> str:
    return f"{round_name} - {_company_role(detail)}"


def _company_role(detail: LeetCodeDiscussDetailExtraction) -> str:
    company = detail.company or "Unknown company"
    role = detail.role or "Unknown role"
    return f"{company} {role}"


def _target_domains(detail: LeetCodeDiscussDetailExtraction) -> list[str]:
    question_text = " ".join(
        question for round_item in detail.rounds for question in round_item.questions
    )
    comment_text = " ".join(detail.high_signal_comments)
    return classify_technical_domains(
        detail.title,
        detail.clean_text,
        question_text,
        comment_text,
        existing=["distributed_systems"],
    )


def _depth_level(round_name: str, questions: list[str]) -> InterviewDepthLevel:
    text = f"{round_name} {' '.join(questions)}".lower()
    if any(
        keyword in text
        for keyword in (
            "system design",
            "design ",
            "ranking service",
            "backpressure",
            "rollback",
            "monitoring",
            "production",
        )
    ):
        return InterviewDepthLevel.PRODUCTION
    if any(keyword in text for keyword in ("rag", "tool", "prompt injection", "safety")):
        return InterviewDepthLevel.APPLICATION
    return InterviewDepthLevel.APPLICATION
