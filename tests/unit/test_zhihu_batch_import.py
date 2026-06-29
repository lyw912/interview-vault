import json
from pathlib import Path

from sqlmodel import Session, select
from typer.testing import CliRunner

from job_intel.app.cli import app as cli_app
from job_intel.db.models import (
    ArchiveRecord,
    AuthMode,
    Candidate,
    CandidateNextAction,
    DiscoveryResult,
    Query,
    QueryType,
    Source,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.extraction.zhihu_batch_import import import_zhihu_search_json

FIXTURE_PATH = Path("tests/fixtures/json/zhihu/search_v3_sample.json")


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'zhihu-import.db'}")
    init_db(engine)
    return Session(engine)


def test_import_zhihu_search_json_creates_candidates_and_archive(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"

    with build_session(tmp_path) as session:
        result = import_zhihu_search_json(
            session,
            data_dir=data_dir,
            json_path=FIXTURE_PATH,
            query_text="AI Agent 面试",
        )
        source = session.get(Source, "zhihu")
        queries = session.exec(select(Query)).all()
        discoveries = session.exec(select(DiscoveryResult)).all()
        candidates = session.exec(select(Candidate)).all()
        archive_records = session.exec(select(ArchiveRecord)).all()

    assert len(result.items) == 2
    assert result.created_count == 2
    assert result.deduped_count == 0
    assert source is not None
    assert source.connector == "zhihu"
    assert source.auth_mode == AuthMode.COOKIE
    assert len(queries) == 1
    assert queries[0].query_type == QueryType.PLATFORM_INTERNAL
    assert queries[0].query_text == "AI Agent 面试"
    assert {item.platform_item_id for item in discoveries} == {"answer:12345", "article:67890"}
    assert len(candidates) == 2
    assert all(
        candidate.next_action == CandidateNextAction.ARCHIVE_ONLY for candidate in candidates
    )
    assert len(archive_records) == 2
    archived_payload = json.loads((data_dir / discoveries[0].raw_payload_path).read_text("utf-8"))
    assert archived_payload["source_id"] == "zhihu"
    assert archived_payload["raw_payload"]["item_type"] in {"answer", "article"}


def test_import_zhihu_search_json_dedupes_repeat_run(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"

    with build_session(tmp_path) as session:
        first = import_zhihu_search_json(
            session,
            data_dir=data_dir,
            json_path=FIXTURE_PATH,
            query_text="AI Agent 面试",
        )
        second = import_zhihu_search_json(
            session,
            data_dir=data_dir,
            json_path=FIXTURE_PATH,
            query_text="AI Agent 面试",
        )
        candidates = session.exec(select(Candidate)).all()

    assert first.created_count == 2
    assert second.created_count == 0
    assert second.deduped_count == 2
    assert len(candidates) == 2


def test_cli_import_zhihu_search_json_uses_offline_fixture(tmp_path: Path) -> None:
    runner = CliRunner()
    db_path = tmp_path / "cli.db"
    data_dir = tmp_path / "cli-data"

    result = runner.invoke(
        cli_app,
        [
            "import-zhihu-search-json",
            "--json-path",
            str(FIXTURE_PATH),
            "--query",
            "AI Agent 面试",
        ],
        env={
            "JOB_INTEL_DATABASE_URL": f"sqlite:///{db_path}",
            "JOB_INTEL_DATA_DIR": str(data_dir),
        },
    )

    assert result.exit_code == 0
    assert "imported: 2 items, created=2, deduped=0" in result.output
