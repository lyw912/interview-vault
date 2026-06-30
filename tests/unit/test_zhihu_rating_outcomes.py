import json
from pathlib import Path

from sqlmodel import Session, select
from typer.testing import CliRunner

from job_intel.app.cli import app as cli_app
from job_intel.db.models import (
    Candidate,
    CandidateNextAction,
    GeneratedBy,
    InterviewQuestionMap,
    Level,
    PrepGap,
    PrepTask,
    PriorityTier,
    QueryType,
    TargetProfile,
    content_sha256,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.extraction.manual_import import SourceImportItem, import_source_item
from job_intel.extraction.zhihu_batch_import import ZHIHU_IMPORT_SPEC, import_zhihu_search_json
from job_intel.knowledge.zhihu_outcomes import (
    DEFAULT_ZHIHU_TARGET_PROFILE_ID,
    evaluate_zhihu_candidate,
    evaluate_zhihu_candidates,
)
from job_intel.scoring.rating import rating_bundle_from_json

FIXTURE_PATH = Path("tests/fixtures/json/zhihu/search_v3_sample.json")


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'zhihu-outcomes.db'}")
    init_db(engine)
    return Session(engine)


def test_evaluate_zhihu_candidate_updates_priority_and_prep_outcome(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"

    with build_session(tmp_path) as session:
        imported = import_zhihu_search_json(
            session,
            data_dir=data_dir,
            json_path=FIXTURE_PATH,
            query_text="AI Agent 面试",
        )
        candidate = next(
            item.candidate
            for item in imported.items
            if item.discovery_result.title == "AI Agent 工程化面试会问什么？"
        )
        outcome = evaluate_zhihu_candidate(session, candidate_id=candidate.id)
        persisted = session.get(Candidate, candidate.id)
        gaps = session.exec(select(PrepGap)).all()
        tasks = session.exec(select(PrepTask)).all()
        question_maps = session.exec(select(InterviewQuestionMap)).all()
        profile = session.get(TargetProfile, DEFAULT_ZHIHU_TARGET_PROFILE_ID)

    assert outcome.priority_decision.priority_tier == PriorityTier.P1
    assert outcome.prep_outcome is not None
    assert persisted is not None
    assert persisted.priority_tier == PriorityTier.P1
    assert persisted.next_action == CandidateNextAction.FETCH
    assert json.loads(persisted.source_role_json) == ["candidate"]
    assert "first_hand_interview" in json.loads(persisted.evidence_type_json)
    assert rating_bundle_from_json(persisted.rating_json).interview_value.level == Level.CRITICAL
    assert len(gaps) == 1
    assert len(tasks) == 1
    assert len(question_maps) == 1
    assert profile is not None


def test_evaluate_zhihu_candidates_produces_fixture_priority_examples(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"

    with build_session(tmp_path) as session:
        import_zhihu_search_json(
            session,
            data_dir=data_dir,
            json_path=FIXTURE_PATH,
            query_text="AI Agent 面试",
        )
        noise_candidate = _add_noise_candidate(session, data_dir)
        evaluated = evaluate_zhihu_candidates(session)
        candidates = session.exec(select(Candidate)).all()
        noise = session.get(Candidate, noise_candidate.id)
        tasks = session.exec(select(PrepTask)).all()

    tiers = {candidate.priority_tier for candidate in candidates}
    assert PriorityTier.P1 in tiers
    assert PriorityTier.P0 in tiers
    assert noise is not None
    assert noise.priority_tier == PriorityTier.P4
    assert noise.next_action == CandidateNextAction.SKIP
    assert len(evaluated) == 3
    assert len(tasks) == 2


def test_cli_evaluate_zhihu_candidates_after_offline_import(tmp_path: Path) -> None:
    runner = CliRunner()
    db_path = tmp_path / "cli.db"
    data_dir = tmp_path / "cli-data"
    env = {
        "JOB_INTEL_DATABASE_URL": f"sqlite:///{db_path}",
        "JOB_INTEL_DATA_DIR": str(data_dir),
    }
    import_result = runner.invoke(
        cli_app,
        [
            "import-zhihu-search-json",
            "--json-path",
            str(FIXTURE_PATH),
            "--query",
            "AI Agent 面试",
        ],
        env=env,
    )
    assert import_result.exit_code == 0

    evaluate_result = runner.invoke(cli_app, ["evaluate-zhihu-candidates"], env=env)

    assert evaluate_result.exit_code == 0
    assert "evaluated: 2 candidates" in evaluate_result.output
    assert "prep_outcomes=2" in evaluate_result.output


def _add_noise_candidate(session: Session, data_dir: Path) -> Candidate:
    result = import_source_item(
        session,
        data_dir=data_dir,
        spec=ZHIHU_IMPORT_SPEC,
        query_text="Java 面试资料",
        query_type=QueryType.PLATFORM_INTERNAL,
        generated_by=GeneratedBy.USER,
        item=SourceImportItem(
            url="https://www.zhihu.com/question/noise/answer/1",
            title="Java 八股速成训练营限时优惠",
            source_text="扫码加入付费社群，领取 1000 道面试题，保证 offer。",
            snippet="扫码加入付费社群，领取 1000 道面试题，保证 offer。",
            platform_item_id="answer:noise",
            raw_payload={
                "platform_item_id": "answer:noise",
                "item_type": "answer",
                "raw": {
                    "url": "https://www.zhihu.com/question/noise/answer/1",
                    "title": "Java 八股速成训练营限时优惠",
                },
            },
        ),
    )
    assert result.candidate.id == content_sha256(
        b"zhihu-candidate:https://www.zhihu.com/question/noise/answer/1"
    )
    assert result.discovery_result.source_id == "zhihu"
    assert result.discovery_result.id is not None
    assert result.candidate.created_at is not None
    assert result.candidate.rating_json == "{}"
    return result.candidate
