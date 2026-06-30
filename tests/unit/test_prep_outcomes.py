import json
from pathlib import Path

import pytest
from sqlmodel import Session

from job_intel.db.models import (
    Confidence,
    InterviewDepthLevel,
    InterviewQuestionMap,
    Level,
    PrepGap,
    PrepGapStatus,
    PrepGapType,
    PrepTaskStatus,
    PriorityTier,
    TargetProfile,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.knowledge.prep import (
    create_interview_question_map,
    create_minimal_prep_outcome,
    create_prep_gap,
    create_target_profile,
)


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'prep.db'}")
    init_db(engine)
    return Session(engine)


def test_create_target_profile_records_json_fields(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        profile = create_target_profile(
            session,
            profile_id="profile-ai-backend",
            name="AI backend interview",
            target_roles=["AI application engineer", "Go backend engineer"],
            target_companies=["ByteDance"],
            target_domains=["ai_agent", "distributed_systems"],
            priority_question_domains=["面试到底问什么", "真实工作里遇到什么具体问题"],
        )

    assert profile.active is True
    assert json.loads(profile.target_roles_json) == [
        "AI application engineer",
        "Go backend engineer",
    ]
    assert json.loads(profile.priority_question_domains_json)[0] == "面试到底问什么"


def test_prep_gap_requires_evidence_refs(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        profile = create_target_profile(
            session,
            profile_id="profile",
            name="Target",
            target_roles=[],
            target_companies=[],
            target_domains=[],
            priority_question_domains=[],
        )

        with pytest.raises(ValueError):
            create_prep_gap(
                session,
                target_profile_id=profile.id,
                gap_type=PrepGapType.KNOWLEDGE,
                title="No evidence",
                evidence_refs=[],
                severity=Level.HIGH,
                confidence=Confidence.MEDIUM,
            )


def test_minimal_prep_outcome_links_gap_task_and_question_map(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        profile = create_target_profile(
            session,
            profile_id="profile",
            name="Target",
            target_roles=["AI application engineer"],
            target_companies=[],
            target_domains=["ai_agent"],
            priority_question_domains=[],
        )

        outcome = create_minimal_prep_outcome(
            session,
            target_profile=profile,
            source_item_id="candidate-1",
            evidence_ref="candidate-1#span-1",
            gap_title="RAG eval failure modes",
            task_title="Read and summarize RAG eval failure modes",
            expected_output="A one-page summary with failure modes and mitigation examples.",
            question_topic="RAG eval",
            root_question="How do you evaluate an Agent workflow in production?",
        )
        persisted_gap = session.get(PrepGap, outcome.prep_gap.id)
        persisted_question_map = session.get(InterviewQuestionMap, outcome.question_map.id)
        task_status = outcome.prep_task.status
        task_priority = outcome.prep_task.priority_tier
        task_source_item_id = outcome.prep_task.source_item_id
        task_id = outcome.prep_task.id

    assert persisted_gap is not None
    assert persisted_gap.status == PrepGapStatus.OPEN
    assert task_status == PrepTaskStatus.PENDING
    assert task_priority == PriorityTier.P1
    assert task_source_item_id == "candidate-1"
    assert outcome.question_map is not None
    assert persisted_question_map is not None
    assert json.loads(persisted_question_map.related_prep_tasks_json) == [task_id]


def test_question_map_requires_evidence_refs(tmp_path: Path) -> None:
    with build_session(tmp_path) as session, pytest.raises(ValueError):
        create_interview_question_map(
            session,
            topic="Go runtime",
            root_question="How does GC affect latency?",
            evidence_refs=[],
            depth_level=InterviewDepthLevel.PRODUCTION,
        )


def test_target_profile_creation_updates_json_fields(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        first = create_target_profile(
            session,
            profile_id="profile",
            name="Target",
            target_roles=["Go backend"],
            target_companies=[],
            target_domains=[],
            priority_question_domains=[],
        )
        second = create_target_profile(
            session,
            profile_id="profile",
            name="Changed",
            target_roles=["Other"],
            target_companies=["OpenAI"],
            target_domains=["rag"],
            priority_question_domains=["真实工作里遇到什么具体问题"],
        )
        persisted = session.get(TargetProfile, "profile")

    assert first.id == second.id
    assert persisted is not None
    assert persisted.name == "Changed"
    assert json.loads(persisted.target_roles_json) == ["Other"]
    assert json.loads(persisted.target_companies_json) == ["OpenAI"]
    assert json.loads(persisted.target_domains_json) == ["rag"]
    assert json.loads(persisted.priority_question_domains_json) == ["真实工作里遇到什么具体问题"]
