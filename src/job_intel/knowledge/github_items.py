import json
from dataclasses import dataclass
from pathlib import Path

from sqlmodel import Session

from job_intel.db.models import (
    ExtractedDocument,
    KnowledgeItem,
    KnowledgeItemType,
    PriorityTier,
    content_sha256,
)


@dataclass(frozen=True)
class GitHubKnowledgeItemResult:
    document: ExtractedDocument
    knowledge_item: KnowledgeItem
    structured: dict[str, object]


def create_github_knowledge_item(
    session: Session,
    *,
    data_dir: Path,
    document_id: str,
) -> GitHubKnowledgeItemResult:
    document = session.get(ExtractedDocument, document_id)
    if document is None:
        msg = f"extracted document not found: {document_id}"
        raise ValueError(msg)
    structured = _load_structured_json(data_dir, document.structured_json_path)
    item_id = content_sha256(f"github-knowledge-item:{document.id}".encode())
    item_type = _item_type(structured)
    item = session.get(KnowledgeItem, item_id)
    if item is None:
        item = KnowledgeItem(
            id=item_id,
            document_id=document.id,
            item_type=item_type,
            question_domains_json=json.dumps(_question_domains(structured), ensure_ascii=False),
            target_domains_json=json.dumps(_target_domains(structured), ensure_ascii=False),
            title=_title(document, structured),
            summary=_summary(structured),
            claims_json=json.dumps(_claims(structured), ensure_ascii=False),
            evidence_refs_json=json.dumps(_evidence_refs(document, structured), ensure_ascii=False),
            priority_tier=_priority(structured),
        )
    else:
        item.item_type = item_type
        item.question_domains_json = json.dumps(_question_domains(structured), ensure_ascii=False)
        item.target_domains_json = json.dumps(_target_domains(structured), ensure_ascii=False)
        item.title = _title(document, structured)
        item.summary = _summary(structured)
        item.claims_json = json.dumps(_claims(structured), ensure_ascii=False)
        item.evidence_refs_json = json.dumps(
            _evidence_refs(document, structured),
            ensure_ascii=False,
        )
        item.priority_tier = _priority(structured)
    session.add(item)
    session.commit()
    session.refresh(item)
    return GitHubKnowledgeItemResult(document=document, knowledge_item=item, structured=structured)


def _load_structured_json(data_dir: Path, relative_path: str) -> dict[str, object]:
    path = data_dir / relative_path
    if not path.exists():
        msg = f"structured extraction file not found: {relative_path}"
        raise ValueError(msg)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        msg = "structured extraction must be a JSON object"
        raise ValueError(msg)
    return payload


def _item_type(structured: dict[str, object]) -> KnowledgeItemType:
    evidence_types = _list_field(structured, "evidence_types")
    if _has_any(structured, "linked_prs") or "release_note" in evidence_types:
        return KnowledgeItemType.EVIDENCE_CHAIN
    return KnowledgeItemType.FRAMEWORK_PAIN_POINT


def _title(document: ExtractedDocument, structured: dict[str, object]) -> str:
    repository = structured.get("repository")
    if isinstance(repository, str) and repository:
        return f"{repository}: {document.title}"
    return document.title


def _summary(structured: dict[str, object]) -> str:
    title = str(structured.get("title") or "GitHub item")
    evidence_types = _list_field(structured, "evidence_types")
    fragments = [f"GitHub evidence from {title}."]
    if "maintainer_comment" in evidence_types:
        fragments.append("Maintainer comments are present.")
    if _has_any(structured, "workarounds"):
        fragments.append("A workaround is recorded.")
    if _has_any(structured, "linked_prs"):
        fragments.append("Linked PR evidence should be followed.")
    if "production_symptom" in evidence_types:
        fragments.append("The thread includes production debugging symptoms.")
    return " ".join(fragments)


def _claims(structured: dict[str, object]) -> list[str]:
    claims = ["The GitHub thread describes a framework or tooling pain point."]
    if _has_any(structured, "maintainer_comments"):
        claims.append("A maintainer or collaborator comment supports the extracted signal.")
    if _has_any(structured, "workarounds"):
        claims.append("The thread includes a concrete workaround.")
    if _has_any(structured, "linked_prs"):
        claims.append("The thread links to PR evidence for follow-up verification.")
    if "release_note" in _list_field(structured, "evidence_types"):
        claims.append("The thread references release/version evidence.")
    return claims


def _evidence_refs(document: ExtractedDocument, structured: dict[str, object]) -> list[str]:
    refs = [f"{document.id}#clean-text"]
    if _has_any(structured, "maintainer_comments"):
        refs.append(f"{document.id}#maintainer-comments")
    if _has_any(structured, "linked_prs"):
        refs.append(f"{document.id}#linked-prs")
    return refs


def _question_domains(structured: dict[str, object]) -> list[str]:
    domains = ["技术/框架的真实痛点和最佳实践"]
    evidence_types = _list_field(structured, "evidence_types")
    if _has_any(structured, "linked_prs") or "release_note" in evidence_types:
        domains.append("从一条内容扩展到证据链")
    if "production_symptom" in evidence_types:
        domains.append("真实工作里遇到什么具体问题")
    return domains


def _target_domains(structured: dict[str, object]) -> list[str]:
    text = " ".join(
        [
            str(structured.get("title") or ""),
            str(structured.get("clean_text") or ""),
            " ".join(_list_field(structured, "maintainer_comments")),
        ]
    ).lower()
    domains = ["GitHub evidence"]
    if any(keyword in text for keyword in ("agent", "tool call", "rag", "trace")):
        domains.append("AI Agent")
    if any(keyword in text for keyword in ("latency", "production", "debugging", "metrics")):
        domains.append("production debugging")
    return domains


def _priority(structured: dict[str, object]) -> PriorityTier:
    evidence_types = set(_list_field(structured, "evidence_types"))
    if {"maintainer_comment", "pr_link"} <= evidence_types:
        return PriorityTier.P1
    if "maintainer_comment" in evidence_types or "production_symptom" in evidence_types:
        return PriorityTier.P2
    return PriorityTier.P3


def _list_field(structured: dict[str, object], key: str) -> list[str]:
    value = structured.get(key)
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if item is not None]


def _has_any(structured: dict[str, object], key: str) -> bool:
    return bool(_list_field(structured, key))
