import json
from pathlib import Path

from sqlmodel import Session, select

from job_intel.connectors.base import FetchedSnapshot as ConnectorFetchedSnapshot
from job_intel.connectors.base import SourceRef
from job_intel.db.models import (
    AuthMode,
    Candidate,
    DiscoveryResult,
    ExtractedDocument,
    KnowledgeItem,
    KnowledgeItemType,
    Level,
    PriorityTier,
    Source,
    SourceType,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.extraction.github_document import create_github_extracted_document
from job_intel.knowledge.github_items import create_github_knowledge_item

FIXTURE_DIR = Path("tests/fixtures/json/github")


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'github-items.db'}")
    init_db(engine)
    return Session(engine)


def add_candidate(session: Session) -> Candidate:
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
        id="candidate-github",
        discovery_result_id=discovery.id,
        dedupe_key="url:candidate-github",
    )
    session.add(source)
    session.add(discovery)
    session.add(candidate)
    session.commit()
    session.refresh(candidate)
    return candidate


def add_github_document(session: Session, *, data_dir: Path) -> ExtractedDocument:
    payload = json.loads((FIXTURE_DIR / "issue_detail_sample.json").read_text("utf-8"))
    candidate = add_candidate(session)
    result = create_github_extracted_document(
        session,
        data_dir=data_dir,
        candidate_id=candidate.id,
        fetched=ConnectorFetchedSnapshot(
            source_ref=SourceRef(
                source_id="github",
                canonical_url="https://github.com/langchain-ai/langgraph/issues/321",
            ),
            fetch_mode="api",
            status="success",
            raw_payload=payload,
        ),
    )
    return result.document


def test_create_github_knowledge_item_from_extracted_document(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    with build_session(tmp_path) as session:
        document = add_github_document(session, data_dir=data_dir)
        document_id = document.id

        result = create_github_knowledge_item(
            session,
            data_dir=data_dir,
            document_id=document_id,
        )

    item = result.knowledge_item
    assert item.item_type == KnowledgeItemType.EVIDENCE_CHAIN
    assert item.priority_tier == PriorityTier.P1
    assert item.title.startswith("langchain-ai/langgraph:")
    assert "Maintainer comments are present" in item.summary
    assert "Linked PR evidence" in item.summary
    assert "从一条内容扩展到证据链" in json.loads(item.question_domains_json)
    target_domains = json.loads(item.target_domains_json)
    assert "ai_agent" in target_domains
    assert "tool_calling" in target_domains
    assert "tracing" in target_domains
    assert "production_debugging" in target_domains
    assert "github_evidence" not in target_domains
    assert any("PR evidence" in claim for claim in json.loads(item.claims_json))
    assert json.loads(item.evidence_refs_json) == [
        f"{document_id}#clean-text",
        f"{document_id}#maintainer-comments",
        f"{document_id}#linked-prs",
    ]


def test_create_github_knowledge_item_is_idempotent(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    with build_session(tmp_path) as session:
        document = add_github_document(session, data_dir=data_dir)

        first = create_github_knowledge_item(
            session,
            data_dir=data_dir,
            document_id=document.id,
        )
        second = create_github_knowledge_item(
            session,
            data_dir=data_dir,
            document_id=document.id,
        )
        items = session.exec(select(KnowledgeItem)).all()

    assert second.knowledge_item.id == first.knowledge_item.id
    assert len(items) == 1


def test_create_github_knowledge_item_rejects_missing_structured_file(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    with build_session(tmp_path) as session:
        document = add_github_document(session, data_dir=data_dir)
        (data_dir / document.structured_json_path).unlink()

        try:
            create_github_knowledge_item(
                session,
                data_dir=data_dir,
                document_id=document.id,
            )
        except ValueError as exc:
            assert "structured extraction file not found" in str(exc)
        else:
            raise AssertionError("expected ValueError")
