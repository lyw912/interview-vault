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
from job_intel.extraction.nowcoder_detail import (
    extract_nowcoder_detail_from_html,
    extract_nowcoder_detail_from_json,
)
from job_intel.knowledge.nowcoder_outcomes import (
    DEFAULT_NOWCODER_TARGET_PROFILE_ID,
    create_nowcoder_question_outcomes,
)

JSON_FIXTURE = Path("tests/fixtures/json/nowcoder/detail_sample.json")
HTML_FIXTURE = Path("tests/fixtures/html/nowcoder_detail_sample.html")


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'nowcoder-outcomes.db'}")
    init_db(engine)
    return Session(engine)


def test_create_nowcoder_question_outcomes_from_json_detail(tmp_path: Path) -> None:
    payload = json.loads(JSON_FIXTURE.read_text(encoding="utf-8"))
    detail = extract_nowcoder_detail_from_json(payload)

    with build_session(tmp_path) as session:
        outcome = create_nowcoder_question_outcomes(
            session,
            detail=detail,
            source_item_id="candidate-nowcoder-10001",
            evidence_prefix="detail-10001",
        )
        profile = session.get(TargetProfile, DEFAULT_NOWCODER_TARGET_PROFILE_ID)
        gaps = session.exec(select(PrepGap)).all()
        tasks = session.exec(select(PrepTask)).all()
        maps = session.exec(select(InterviewQuestionMap)).all()

    assert profile is not None
    assert outcome.target_profile.id == DEFAULT_NOWCODER_TARGET_PROFILE_ID
    target_domains = json.loads(profile.target_domains_json)
    assert "go_backend" in target_domains
    assert "go_runtime" in target_domains
    assert "redis" in target_domains
    assert "cache" in target_domains
    assert "kafka" in target_domains
    assert "message_queue" in target_domains
    assert "distributed_systems" in target_domains
    assert "risk_control" in target_domains
    assert "performance" in target_domains
    assert "interview questions" not in target_domains
    assert "Go backend" not in target_domains
    assert len(gaps) == 1
    assert len(tasks) == 1
    assert tasks[0].priority_tier == PriorityTier.P1
    assert tasks[0].source_item_id == "candidate-nowcoder-10001"
    assert len(maps) == 3
    assert {item.topic for item in maps} == {
        "一面 - 字节跳动 后端开发",
        "二面 - 字节跳动 后端开发",
        "反问 - 字节跳动 后端开发",
    }
    assert maps[0].depth_level == InterviewDepthLevel.SOURCE_CODE
    assert maps[1].depth_level == InterviewDepthLevel.PRODUCTION
    assert json.loads(maps[0].related_prep_tasks_json) == [tasks[0].id]
    assert "detail-10001#round-1" in maps[0].evidence_refs_json


def test_create_nowcoder_question_outcomes_from_html_detail_is_idempotent(
    tmp_path: Path,
) -> None:
    detail = extract_nowcoder_detail_from_html(
        HTML_FIXTURE.read_text(encoding="utf-8"),
        canonical_url="https://www.nowcoder.com/discuss/10002",
    )

    with build_session(tmp_path) as session:
        first = create_nowcoder_question_outcomes(
            session,
            detail=detail,
            source_item_id="candidate-nowcoder-10002",
            evidence_prefix="detail-10002",
        )
        second = create_nowcoder_question_outcomes(
            session,
            detail=detail,
            source_item_id="candidate-nowcoder-10002",
            evidence_prefix="detail-10002",
        )
        maps = session.exec(select(InterviewQuestionMap)).all()
        tasks = session.exec(select(PrepTask)).all()

    assert first.prep_task.id == second.prep_task.id
    assert len(maps) == 2
    assert len(tasks) == 1
    assert maps[0].role == "AI 应用工程师"
    target_domains = json.loads(first.target_profile.target_domains_json)
    assert "ai_agent" in target_domains
    assert "rag" in target_domains
    assert "agent_eval" in target_domains
    assert "tool_calling" in target_domains
    assert "degradation" in target_domains
    assert "observability" in target_domains
    assert "prompt_injection" in target_domains
    assert "security" in target_domains
    assert "production_debugging" in target_domains


def test_create_nowcoder_question_outcomes_skips_detail_without_rounds(tmp_path: Path) -> None:
    detail = extract_nowcoder_detail_from_json(
        {
            "title": "流程记录",
            "content": "今天投递，等待笔试通知。",
            "url": "https://www.nowcoder.com/discuss/empty",
        }
    )

    with build_session(tmp_path) as session:
        outcome = create_nowcoder_question_outcomes(
            session,
            detail=detail,
            source_item_id="candidate-empty",
            evidence_prefix="detail-empty",
        )
        maps = session.exec(select(InterviewQuestionMap)).all()
        tasks = session.exec(select(PrepTask)).all()

    assert outcome.question_maps == []
    assert outcome.prep_task is None
    assert maps == []
    assert tasks == []
