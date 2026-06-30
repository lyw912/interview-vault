import json
from datetime import UTC, datetime
from pathlib import Path

from sqlmodel import Session, select
from typer.testing import CliRunner

from job_intel.app.cli import app as cli_app
from job_intel.connectors.base import DiscoveryResult as ConnectorDiscoveryResult
from job_intel.db.models import (
    ArchiveRecord,
    Candidate,
    CandidateNextAction,
    DiscoveryResult,
    GeneratedBy,
    QueryType,
    Source,
    SourceType,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.extraction.manual_import import (
    MANUAL_SOURCE_ID,
    ManualImportInput,
    SourceImportSpec,
    canonicalize_url,
    import_discovery_results,
    import_manual_item,
)


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'manual.db'}")
    init_db(engine)
    return Session(engine)


def test_canonicalize_url_rejects_empty_input() -> None:
    try:
        canonicalize_url("   ")
    except ValueError as exc:
        assert "must not be empty" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_manual_import_creates_source_discovery_candidate_and_archive(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"

    with build_session(tmp_path) as session:
        result = import_manual_item(
            session,
            data_dir=data_dir,
            item=ManualImportInput(
                url="https://example.com/interview",
                title="Agent eval interview notes",
                source_text="Detailed notes about RAG eval failures.",
                snippet="RAG eval failures",
                author="candidate-a",
            ),
        )
        source = session.get(Source, MANUAL_SOURCE_ID)
        discovery = session.get(DiscoveryResult, result.discovery_result.id)
        candidate = session.get(Candidate, result.candidate.id)
        archive_records = session.exec(select(ArchiveRecord)).all()

    assert result.created_candidate is True
    assert source is not None
    assert discovery is not None
    assert candidate is not None
    assert discovery.raw_payload_path is not None
    assert (data_dir / discovery.raw_payload_path).exists()
    assert candidate.discovery_result_id == discovery.id
    assert candidate.next_action == CandidateNextAction.ARCHIVE_ONLY
    assert len(archive_records) == 1


def test_manual_import_dedupes_same_url_to_one_candidate(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"

    with build_session(tmp_path) as session:
        first = import_manual_item(
            session,
            data_dir=data_dir,
            item=ManualImportInput(
                url="https://example.com/same",
                title="First title",
                source_text="first",
            ),
        )
        second = import_manual_item(
            session,
            data_dir=data_dir,
            item=ManualImportInput(
                url="https://example.com/same",
                title="Updated title",
                source_text="second",
            ),
        )
        candidates = session.exec(select(Candidate)).all()
        discovery = session.get(DiscoveryResult, first.discovery_result.id)

    assert first.candidate.id == second.candidate.id
    assert first.created_candidate is True
    assert second.created_candidate is False
    assert len(candidates) == 1
    assert discovery is not None
    assert discovery.title == "Updated title"


def test_import_discovery_results_ranks_before_creating_candidates(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    old_first = ConnectorDiscoveryResult(
        source_id="test_source",
        title="Old popular backend interview",
        canonical_url="https://example.com/old",
        snippet="backend interview",
        published_at=None,
        raw_payload={"platform_item_id": "test:old", "comment_count": 100},
    )
    fresh_second = ConnectorDiscoveryResult(
        source_id="test_source",
        title="2025 字节后端面经",
        canonical_url="https://example.com/fresh",
        snippet="Go Redis 风控",
        published_at=datetime(2025, 9, 1, tzinfo=UTC),
        raw_payload={
            "platform_item_id": "test:fresh",
            "comment_count": 10,
        },
    )

    with build_session(tmp_path) as session:
        batch = import_discovery_results(
            session,
            data_dir=data_dir,
            spec=SourceImportSpec(
                source_id="test_source",
                name="Test Source",
                connector="test",
                source_type=SourceType.PLATFORM,
            ),
            query_text="后端 面经",
            query_type=QueryType.PLATFORM_INTERNAL,
            generated_by=GeneratedBy.USER,
            results=[old_first, fresh_second],
        )
        first_discovery = batch.items[0].discovery_result
        first_url = first_discovery.canonical_url
        first_original_rank = first_discovery.original_rank
        first_payload_path = first_discovery.raw_payload_path

    assert first_url == "https://example.com/fresh"
    assert first_original_rank == 2
    assert first_payload_path is not None
    archived_payload = json.loads((data_dir / first_payload_path).read_text("utf-8"))
    assert "rank_reasons" in archived_payload
    assert archived_payload["ranking_signals"]["source_rank"] == 2


def test_cli_doctor_still_loads_after_manual_import_command() -> None:
    runner = CliRunner()

    result = runner.invoke(cli_app, ["doctor"])

    assert result.exit_code == 0
    assert "job-intel: ok" in result.output
