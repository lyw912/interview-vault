from pathlib import Path

from sqlmodel import Session

from job_intel.db.models import (
    ExtractedDocument,
    ExtractionConfidence,
    FetchedSnapshot,
    FetchMode,
    KnowledgeItem,
    KnowledgeItemType,
    ObsidianProjection,
    PriorityTier,
    SnapshotStatus,
)
from job_intel.db.session import create_db_engine, init_db
from job_intel.exports.obsidian.markdown import (
    export_knowledge_item_markdown,
    render_knowledge_item_markdown,
)


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'obsidian.db'}")
    init_db(engine)
    return Session(engine)


def add_knowledge_item(session: Session) -> KnowledgeItem:
    snapshot = FetchedSnapshot(
        id="snapshot-1",
        candidate_id="candidate-1",
        fetch_mode=FetchMode.MANUAL_IMPORT,
        status=SnapshotStatus.SUCCESS,
    )
    document = ExtractedDocument(
        id="doc-1",
        snapshot_id="snapshot-1",
        title="RAG eval failures",
        clean_text_path="archive/markdown/a.md",
        structured_json_path="archive/json/a.json",
        extraction_confidence=ExtractionConfidence.HIGH,
    )
    item = KnowledgeItem(
        id="ki-1",
        document_id="doc-1",
        item_type=KnowledgeItemType.INTERVIEW_QUESTION,
        question_domains_json='["面试到底问什么"]',
        target_domains_json='["AI Agent"]',
        title="RAG Eval Failures",
        summary="Production Agent workflows need eval beyond happy-path tests.",
        evidence_refs_json='["doc-1#span-1"]',
        priority_tier=PriorityTier.P1,
    )
    session.add(snapshot)
    session.add(document)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def test_render_knowledge_item_markdown_has_frontmatter_and_body(tmp_path: Path) -> None:
    with build_session(tmp_path) as session:
        item = add_knowledge_item(session)

        markdown = render_knowledge_item_markdown(knowledge_item=item, source_hash="hash-1")

    assert markdown.startswith("---\n")
    assert "id: ki-1" in markdown
    assert "priority_tier: P1" in markdown
    assert "# RAG Eval Failures" in markdown
    assert "Production Agent workflows" in markdown


def test_export_knowledge_item_writes_note_and_projection(tmp_path: Path) -> None:
    exports_dir = tmp_path / "obsidian"
    with build_session(tmp_path) as session:
        item = add_knowledge_item(session)

        result = export_knowledge_item_markdown(
            session,
            exports_dir=exports_dir,
            knowledge_item=item,
            source_hash="hash-1",
        )
        projection = session.get(ObsidianProjection, result.projection.id)

    assert result.note_path.exists()
    assert result.note_path.read_text(encoding="utf-8").startswith("---\n")
    assert projection is not None
    assert projection.export_status == "exported"
    assert projection.note_path.endswith("rag-eval-failures-ki-1.md")
    assert projection.source_hash == "hash-1"


def test_export_knowledge_item_updates_existing_projection(tmp_path: Path) -> None:
    exports_dir = tmp_path / "obsidian"
    with build_session(tmp_path) as session:
        item = add_knowledge_item(session)
        first = export_knowledge_item_markdown(
            session,
            exports_dir=exports_dir,
            knowledge_item=item,
            source_hash="hash-1",
        )
        item.summary = "Updated summary."
        session.add(item)
        session.commit()

        second = export_knowledge_item_markdown(
            session,
            exports_dir=exports_dir,
            knowledge_item=item,
            source_hash="hash-2",
        )

    assert first.projection.id == second.projection.id
    assert second.projection.source_hash == "hash-2"
    assert "Updated summary." in second.note_path.read_text(encoding="utf-8")
