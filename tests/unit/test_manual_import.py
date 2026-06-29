from pathlib import Path

from sqlmodel import Session, select
from typer.testing import CliRunner

from job_intel.app.cli import app as cli_app
from job_intel.db.models import (
    ArchiveRecord,
    Candidate,
    CandidateNextAction,
    DiscoveryResult,
    Source,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.extraction.manual_import import (
    MANUAL_SOURCE_ID,
    ManualImportInput,
    canonicalize_url,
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


def test_cli_doctor_still_loads_after_manual_import_command() -> None:
    runner = CliRunner()

    result = runner.invoke(cli_app, ["doctor"])

    assert result.exit_code == 0
    assert "job-intel: ok" in result.output
