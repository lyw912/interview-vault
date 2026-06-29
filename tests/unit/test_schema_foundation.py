from pathlib import Path

from sqlalchemy import inspect
from sqlmodel import Session, select

from job_intel.db.models import (
    AuthMode,
    Candidate,
    CandidateNextAction,
    DiscoveryResult,
    Level,
    PriorityTier,
    Query,
    QueryType,
    Source,
    SourceType,
    Task,
    TaskStatus,
    TaskType,
    content_sha256,
)
from job_intel.db.session import (
    create_db_engine,
    ensure_sqlite_parent_dir,
    init_db,
    sqlite_pragma_value,
)


def test_content_hash_is_stable_sha256() -> None:
    assert content_sha256(b"job-intel") == (
        "a5abd433b56c275f1929a72bbc7c5e4192c2ce4dcf1dbdfc98058bdd2f0291bd"
    )


def test_schema_tables_create_in_sqlite(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'schema.db'}"
    engine = create_db_engine(database_url)

    init_db(engine)

    table_names = set(inspect(engine).get_table_names())
    assert {
        "source",
        "query",
        "task",
        "task_attempt",
        "expansion_budget",
        "discovery_result",
        "candidate",
        "fetched_snapshot",
        "extracted_document",
        "knowledge_item",
        "expansion_task",
        "source_health",
        "connector_error",
        "llm_run",
        "safety_event",
        "feedback_rule",
        "target_profile",
        "prep_gap",
        "prep_task",
        "interview_question_map",
    }.issubset(table_names)


def test_sqlite_pragmas_are_applied(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'pragma.db'}")

    assert sqlite_pragma_value(engine, "journal_mode") == "wal"
    assert sqlite_pragma_value(engine, "busy_timeout") == "5000"


def test_p0_minimal_rows_can_be_persisted(tmp_path: Path) -> None:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'persist.db'}")
    init_db(engine)

    with Session(engine) as session:
        session.add(
            Source(
                id="manual",
                name="Manual import",
                type=SourceType.PLATFORM,
                connector="manual",
                auth_mode=AuthMode.NONE,
                default_priority=Level.MEDIUM,
                risk_level=Level.LOW,
            )
        )
        session.add(
            Query(
                id="query-manual-001",
                source_id="manual",
                provider="manual",
                query_text="AI Agent eval interview",
                query_type=QueryType.WEB,
            )
        )
        session.add(
            Task(
                id="task-score-001",
                task_type=TaskType.SCORE,
                payload_json='{"candidate_id":"candidate-001"}',
                status=TaskStatus.PENDING,
                idempotency_key="score:candidate-001",
                source_id="manual",
            )
        )
        session.add(
            DiscoveryResult(
                id="discovery-001",
                source_id="manual",
                query_id="query-manual-001",
                canonical_url="https://example.com/interview",
                title="AI Agent eval interview notes",
                snippet="Prompt eval and production failures.",
            )
        )
        session.add(
            Candidate(
                id="candidate-001",
                discovery_result_id="discovery-001",
                dedupe_key="url:https://example.com/interview",
                priority_tier=PriorityTier.P1,
                next_action=CandidateNextAction.FETCH,
            )
        )
        session.commit()

    with Session(engine) as session:
        candidate = session.exec(select(Candidate)).one()
        task = session.exec(select(Task)).one()

    assert candidate.priority_tier == PriorityTier.P1
    assert candidate.next_action == CandidateNextAction.FETCH
    assert task.status == TaskStatus.PENDING


def test_sqlite_parent_directory_is_created(tmp_path: Path) -> None:
    database_path = tmp_path / "nested" / "job_intel.db"

    ensure_sqlite_parent_dir(f"sqlite:///{database_path}")

    assert database_path.parent.exists()
