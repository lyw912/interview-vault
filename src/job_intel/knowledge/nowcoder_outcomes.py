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
from job_intel.extraction.nowcoder_detail import NowcoderDetailExtraction
from job_intel.knowledge.prep import (
    create_interview_question_map,
    create_minimal_prep_outcome,
    create_target_profile,
)

DEFAULT_NOWCODER_TARGET_PROFILE_ID = "profile-nowcoder-interview-prep"


@dataclass(frozen=True)
class NowcoderQuestionOutcome:
    target_profile: TargetProfile
    prep_gap: PrepGap | None
    prep_task: PrepTask | None
    question_maps: list[InterviewQuestionMap]


def create_nowcoder_question_outcomes(
    session: Session,
    *,
    detail: NowcoderDetailExtraction,
    source_item_id: str,
    evidence_prefix: str,
) -> NowcoderQuestionOutcome:
    profile = create_target_profile(
        session,
        profile_id=DEFAULT_NOWCODER_TARGET_PROFILE_ID,
        name="Nowcoder interview question prep",
        target_roles=["AI application engineer", "Go backend engineer", "backend engineer"],
        target_companies=["ByteDance", "TikTok Shop"],
        target_domains=_target_domains(detail),
        priority_question_domains=[
            "面试到底问什么",
            "题目、追问链路、轮次和公司/岗位差异",
            "候选人如何准备和复盘",
        ],
    )

    rounds_with_questions = [round_item for round_item in detail.rounds if round_item.questions]
    if not rounds_with_questions:
        return NowcoderQuestionOutcome(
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

    return NowcoderQuestionOutcome(
        target_profile=profile,
        prep_gap=minimal.prep_gap,
        prep_task=minimal.prep_task,
        question_maps=question_maps,
    )


def _gap_title(detail: NowcoderDetailExtraction) -> str:
    company_role = _company_role(detail)
    return f"Extract Nowcoder interview question map for {company_role}"


def _task_title(detail: NowcoderDetailExtraction) -> str:
    company_role = _company_role(detail)
    return f"Summarize rounds and follow-ups from {company_role}"


def _expected_output(detail: NowcoderDetailExtraction) -> str:
    return (
        "A round-by-round question map with root questions, follow-ups, tested skills, "
        f"and prep actions for {_company_role(detail)}."
    )


def _topic(detail: NowcoderDetailExtraction, round_name: str) -> str:
    return f"{round_name} - {_company_role(detail)}"


def _company_role(detail: NowcoderDetailExtraction) -> str:
    company = detail.company or "Unknown company"
    role = detail.role or "Unknown role"
    return f"{company} {role}"


def _target_domains(detail: NowcoderDetailExtraction) -> list[str]:
    question_text = " ".join(
        question for round_item in detail.rounds for question in round_item.questions
    )
    comment_text = " ".join(detail.high_signal_comments)
    return classify_technical_domains(
        detail.title,
        detail.clean_text,
        question_text,
        comment_text,
        existing=["ai_agent", "go_backend", "distributed_systems", "risk_control"],
    )


def _depth_level(round_name: str, questions: list[str]) -> InterviewDepthLevel:
    text = f"{round_name} {' '.join(questions)}"
    if any(keyword in text for keyword in ("项目深挖", "线上", "pprof", "回滚", "堆积")):
        return InterviewDepthLevel.PRODUCTION
    if any(keyword in text for keyword in ("GC", "GMP", "源码", "调度")):
        return InterviewDepthLevel.SOURCE_CODE
    return InterviewDepthLevel.APPLICATION
