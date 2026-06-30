import json
from pathlib import Path

from sqlmodel import Session, select

from job_intel.db.models import (
    InterviewDepthLevel,
    InterviewQuestionMap,
    PrepGap,
    PrepTask,
    PriorityTier,
    TargetProfile,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.extraction.leetcode_discuss_detail import (
    extract_leetcode_discuss_detail_from_html,
    extract_leetcode_discuss_detail_from_json,
)
from job_intel.knowledge.leetcode_discuss_outcomes import (
    DEFAULT_LEETCODE_DISCUSS_TARGET_PROFILE_ID,
    create_leetcode_discuss_question_outcomes,
)

JSON_FIXTURE = Path("tests/fixtures/json/leetcode/detail_sample.json")
HTML_FIXTURE = Path("tests/fixtures/html/leetcode_discuss_detail_sample.html")


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'leetcode-outcomes.db'}")
    init_db(engine)
    return Session(engine)


def test_create_leetcode_question_outcomes_from_json_detail(tmp_path: Path) -> None:
    payload = json.loads(JSON_FIXTURE.read_text("utf-8"))
    detail = extract_leetcode_discuss_detail_from_json(payload)

    with build_session(tmp_path) as session:
        outcome = create_leetcode_discuss_question_outcomes(
            session,
            detail=detail,
            source_item_id="candidate-leetcode-10001",
            evidence_prefix="lc-detail-10001",
        )
        profile = session.get(TargetProfile, DEFAULT_LEETCODE_DISCUSS_TARGET_PROFILE_ID)
        gaps = session.exec(select(PrepGap)).all()
        tasks = session.exec(select(PrepTask)).all()
        maps = session.exec(select(InterviewQuestionMap)).all()

    assert profile is not None
    assert outcome.target_profile.id == DEFAULT_LEETCODE_DISCUSS_TARGET_PROFILE_ID
    target_domains = json.loads(profile.target_domains_json)
    assert "database" in target_domains
    assert "cache" in target_domains
    assert "kafka" in target_domains
    assert "message_queue" in target_domains
    assert "distributed_systems" in target_domains
    assert "consistency" in target_domains
    assert "rate_limiting" in target_domains
    assert "production_debugging" in target_domains
    assert "interview questions" not in target_domains
    assert "system design" not in target_domains
    assert "backend" not in target_domains
    assert len(gaps) == 1
    assert len(tasks) == 1
    assert tasks[0].priority_tier == PriorityTier.P1
    assert tasks[0].source_item_id == "candidate-leetcode-10001"
    assert len(maps) == 3
    assert {item.topic for item in maps} == {
        "Phone Screen - TikTok Backend Engineer",
        "Onsite - TikTok Backend Engineer",
        "Behavioral - TikTok Backend Engineer",
    }
    assert maps[0].depth_level == InterviewDepthLevel.APPLICATION
    assert maps[1].depth_level == InterviewDepthLevel.PRODUCTION
    assert json.loads(maps[0].related_prep_tasks_json) == [tasks[0].id]


def test_create_leetcode_question_outcomes_from_html_detail_is_idempotent(
    tmp_path: Path,
) -> None:
    detail = extract_leetcode_discuss_detail_from_html(
        HTML_FIXTURE.read_text("utf-8"),
        canonical_url=(
            "https://leetcode.com/discuss/interview-experience/10002/"
            "openai-applied-ai-engineer-interview"
        ),
    )

    with build_session(tmp_path) as session:
        first = create_leetcode_discuss_question_outcomes(
            session,
            detail=detail,
            source_item_id="candidate-leetcode-10002",
            evidence_prefix="lc-detail-10002",
        )
        second = create_leetcode_discuss_question_outcomes(
            session,
            detail=detail,
            source_item_id="candidate-leetcode-10002",
            evidence_prefix="lc-detail-10002",
        )
        maps = session.exec(select(InterviewQuestionMap)).all()
        tasks = session.exec(select(PrepTask)).all()

    assert first.prep_task.id == second.prep_task.id
    assert len(maps) == 4
    assert len(tasks) == 1
    assert maps[2].depth_level == InterviewDepthLevel.PRODUCTION
    assert maps[0].role == "Applied AI Engineer"
    target_domains = json.loads(first.target_profile.target_domains_json)
    assert "ai_agent" in target_domains
    assert "rag" in target_domains
    assert "tool_calling" in target_domains
    assert "observability" in target_domains
    assert "production_debugging" in target_domains
    assert "prompt_injection" in target_domains
    assert "security" in target_domains


def test_create_leetcode_question_outcomes_skips_detail_without_rounds(tmp_path: Path) -> None:
    detail = extract_leetcode_discuss_detail_from_json(
        {
            "title": "Offer timeline",
            "content": "I applied last week and am waiting for recruiter feedback.",
            "url": "https://leetcode.com/discuss/interview-experience/empty",
        }
    )

    with build_session(tmp_path) as session:
        outcome = create_leetcode_discuss_question_outcomes(
            session,
            detail=detail,
            source_item_id="candidate-empty",
            evidence_prefix="lc-detail-empty",
        )
        maps = session.exec(select(InterviewQuestionMap)).all()
        tasks = session.exec(select(PrepTask)).all()

    assert outcome.question_maps == []
    assert outcome.prep_task is None
    assert maps == []
    assert tasks == []
