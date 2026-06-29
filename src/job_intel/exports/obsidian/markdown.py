import re
from dataclasses import dataclass
from pathlib import Path

import yaml
from sqlmodel import Session

from job_intel.db.models import (
    KnowledgeItem,
    ObsidianExportStatus,
    ObsidianProjection,
    content_sha256,
)


@dataclass(frozen=True)
class ObsidianExportResult:
    projection: ObsidianProjection
    note_path: Path


def _slugify(value: str) -> str:
    lowered = value.lower()
    slug = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "-", lowered).strip("-")
    return slug or "knowledge-item"


def _frontmatter(knowledge_item: KnowledgeItem, source_hash: str) -> dict[str, object]:
    return {
        "id": knowledge_item.id,
        "item_type": knowledge_item.item_type.value,
        "priority_tier": knowledge_item.priority_tier.value,
        "question_domains": knowledge_item.question_domains_json,
        "target_domains": knowledge_item.target_domains_json,
        "source_hash": source_hash,
    }


def render_knowledge_item_markdown(
    *,
    knowledge_item: KnowledgeItem,
    source_hash: str,
) -> str:
    frontmatter = yaml.safe_dump(
        _frontmatter(knowledge_item, source_hash),
        allow_unicode=True,
        sort_keys=False,
    ).strip()
    return (
        f"---\n{frontmatter}\n---\n\n"
        f"# {knowledge_item.title}\n\n"
        "## Summary\n\n"
        f"{knowledge_item.summary}\n\n"
        "## Evidence\n\n"
        f"{knowledge_item.evidence_refs_json}\n"
    )


def export_knowledge_item_markdown(
    session: Session,
    *,
    exports_dir: Path,
    knowledge_item: KnowledgeItem,
    source_hash: str,
) -> ObsidianExportResult:
    note_title = knowledge_item.title
    relative_note_path = Path("knowledge") / f"{_slugify(note_title)}-{knowledge_item.id[:8]}.md"
    absolute_note_path = exports_dir / relative_note_path
    markdown = render_knowledge_item_markdown(
        knowledge_item=knowledge_item,
        source_hash=source_hash,
    )
    absolute_note_path.parent.mkdir(parents=True, exist_ok=True)
    absolute_note_path.write_text(markdown, encoding="utf-8")
    exported_hash = content_sha256(markdown.encode())

    projection_id = content_sha256(f"obsidian:{knowledge_item.id}:{relative_note_path}".encode())
    projection = session.get(ObsidianProjection, projection_id)
    if projection is None:
        projection = ObsidianProjection(
            id=projection_id,
            knowledge_item_id=knowledge_item.id,
            vault_path=str(exports_dir),
            note_title=note_title,
            note_path=relative_note_path.as_posix(),
            source_hash=source_hash,
            exported_hash=exported_hash,
            export_status=ObsidianExportStatus.EXPORTED,
        )
    else:
        projection.note_title = note_title
        projection.note_path = relative_note_path.as_posix()
        projection.source_hash = source_hash
        projection.exported_hash = exported_hash
        projection.export_status = ObsidianExportStatus.EXPORTED
    session.add(projection)
    session.commit()
    session.refresh(projection)
    return ObsidianExportResult(projection=projection, note_path=absolute_note_path)
