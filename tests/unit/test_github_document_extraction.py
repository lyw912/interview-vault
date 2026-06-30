import json
from pathlib import Path

from sqlmodel import Session, select

from job_intel.connectors.base import FetchedSnapshot as ConnectorFetchedSnapshot
from job_intel.connectors.base import SourceRef
from job_intel.db.models import (
    ArchiveRecord,
    AuthMode,
    Candidate,
    DiscoveryResult,
    ExtractedDocument,
    FetchedSnapshot,
    Level,
    Source,
    SourceType,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.extraction.github_document import create_github_extracted_document

FIXTURE_DIR = Path("tests/fixtures/json/github")


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'github-document.db'}")
    init_db(engine)
    return Session(engine)


def add_candidate(session: Session, *, candidate_id: str = "candidate-github") -> Candidate:
    source = Source(
        id="github",
        name="GitHub",
        type=SourceType.GITHUB,
        connector="github",
        auth_mode=AuthMode.API_KEY,
        default_priority=Level.MEDIUM,
        risk_level=Level.LOW,
    )
    discovery = DiscoveryResult(
        id="discovery-github",
        source_id="github",
        platform_item_id="issue:langchain-ai/langgraph#321",
        canonical_url="https://github.com/langchain-ai/langgraph/issues/321",
        title="Tool calling retries lose trace context",
    )
    candidate = Candidate(
        id=candidate_id,
        discovery_result_id=discovery.id,
        dedupe_key=f"url:{candidate_id}",
    )
    session.add(source)
    session.add(discovery)
    session.add(candidate)
    session.commit()
    session.refresh(candidate)
    return candidate


def connector_snapshot(payload: dict[str, object], *, url: str) -> ConnectorFetchedSnapshot:
    return ConnectorFetchedSnapshot(
        source_ref=SourceRef(source_id="github", canonical_url=url),
        fetch_mode="api",
        status="success",
        raw_payload=payload,
    )


def test_create_github_extracted_document_from_issue_detail(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    payload = json.loads((FIXTURE_DIR / "issue_detail_sample.json").read_text("utf-8"))
    with build_session(tmp_path) as session:
        candidate = add_candidate(session)

        result = create_github_extracted_document(
            session,
            data_dir=data_dir,
            candidate_id=candidate.id,
            fetched=connector_snapshot(
                payload,
                url="https://github.com/langchain-ai/langgraph/issues/321",
            ),
        )
        archive_records = session.exec(select(ArchiveRecord)).all()
        snapshot = session.get(FetchedSnapshot, result.snapshot.id)
        document = session.get(ExtractedDocument, result.document.id)

    assert snapshot is not None
    assert snapshot.raw_json_path is not None
    assert (data_dir / snapshot.raw_json_path).exists()
    assert document is not None
    assert document.title == "Tool calling retries lose trace context"
    assert json.loads(document.source_role_json) == [
        "framework_user",
        "open_source_maintainer",
    ]
    assert "maintainer_comment" in json.loads(document.evidence_type_json)
    assert (data_dir / document.clean_text_path).read_text(encoding="utf-8").startswith(
        "When a tool call fails"
    )
    structured = json.loads((data_dir / document.structured_json_path).read_text("utf-8"))
    assert structured["repository"] == "langchain-ai/langgraph"
    assert structured["source_roles"] == ["framework_user", "open_source_maintainer"]
    assert structured["extraction_confidence"] == "high"
    assert len(archive_records) == 3


def test_create_github_extracted_document_from_discussion_detail(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    payload = json.loads((FIXTURE_DIR / "discussion_detail_sample.json").read_text("utf-8"))
    with build_session(tmp_path) as session:
        candidate = add_candidate(session)

        result = create_github_extracted_document(
            session,
            data_dir=data_dir,
            candidate_id=candidate.id,
            fetched=connector_snapshot(
                payload,
                url="https://github.com/openai/openai-cookbook/discussions/42",
            ),
        )

    assert result.document.title == "Evaluating agent tool-use reliability in production"
    assert result.document.comments_summary is not None
    assert "release dashboards" in result.document.comments_summary
    assert json.loads(result.document.entities_json)["item_type"] == "discussion"


def test_create_github_extracted_document_is_idempotent(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    payload = json.loads((FIXTURE_DIR / "issue_detail_sample.json").read_text("utf-8"))
    fetched = connector_snapshot(
        payload,
        url="https://github.com/langchain-ai/langgraph/issues/321",
    )
    with build_session(tmp_path) as session:
        candidate = add_candidate(session)

        first = create_github_extracted_document(
            session,
            data_dir=data_dir,
            candidate_id=candidate.id,
            fetched=fetched,
        )
        second = create_github_extracted_document(
            session,
            data_dir=data_dir,
            candidate_id=candidate.id,
            fetched=fetched,
        )
        snapshots = session.exec(select(FetchedSnapshot)).all()
        documents = session.exec(select(ExtractedDocument)).all()

    assert second.snapshot.id == first.snapshot.id
    assert second.document.id == first.document.id
    assert len(snapshots) == 1
    assert len(documents) == 1


def test_create_github_extracted_document_rejects_failed_snapshot(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        candidate = add_candidate(session)

        try:
            create_github_extracted_document(
                session,
                data_dir=tmp_path / "data",
                candidate_id=candidate.id,
                fetched=ConnectorFetchedSnapshot(
                    source_ref=SourceRef(
                        source_id="github",
                        canonical_url="https://github.com/example/repo/issues/1",
                    ),
                    fetch_mode="api",
                    status="failed",
                    error="not found",
                ),
            )
        except ValueError as exc:
            assert "successful fetched snapshot" in str(exc)
        else:
            raise AssertionError("expected ValueError")
