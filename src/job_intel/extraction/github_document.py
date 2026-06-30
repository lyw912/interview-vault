import json
from dataclasses import asdict, dataclass
from pathlib import Path

from sqlmodel import Session

from job_intel.archive.writer import write_archive_blob
from job_intel.connectors.base import FetchedSnapshot as ConnectorFetchedSnapshot
from job_intel.db.models import (
    ExtractedDocument,
    ExtractionConfidence,
    FetchedSnapshot,
    FetchMode,
    SnapshotStatus,
    content_sha256,
)
from job_intel.extraction.github_detail import (
    GitHubDetailExtraction,
    extract_github_discussion_detail,
    extract_github_issue_detail,
)


@dataclass(frozen=True)
class GitHubDocumentExtractionResult:
    snapshot: FetchedSnapshot
    document: ExtractedDocument
    detail: GitHubDetailExtraction


def create_github_extracted_document(
    session: Session,
    *,
    data_dir: Path,
    candidate_id: str,
    fetched: ConnectorFetchedSnapshot,
) -> GitHubDocumentExtractionResult:
    if fetched.status != "success":
        msg = "GitHub extracted document requires successful fetched snapshot"
        raise ValueError(msg)
    if not isinstance(fetched.raw_payload, dict):
        msg = "GitHub extracted document requires dict raw payload"
        raise ValueError(msg)

    detail = _extract_detail(fetched.raw_payload)
    raw_archive = write_archive_blob(
        session,
        data_dir=data_dir,
        content=json.dumps(fetched.raw_payload, ensure_ascii=False, sort_keys=True).encode(),
        media_type="application/json",
    )
    clean_text_archive = write_archive_blob(
        session,
        data_dir=data_dir,
        content=detail.clean_text.encode(),
        media_type="text/plain",
    )
    structured_payload = _structured_payload(detail)
    structured_archive = write_archive_blob(
        session,
        data_dir=data_dir,
        content=json.dumps(structured_payload, ensure_ascii=False, sort_keys=True).encode(),
        media_type="application/json",
    )

    snapshot = _upsert_snapshot(
        session,
        candidate_id=candidate_id,
        fetched=fetched,
        raw_json_path=raw_archive.record.relative_path,
    )
    document = _upsert_document(
        session,
        snapshot_id=snapshot.id,
        detail=detail,
        clean_text_path=clean_text_archive.record.relative_path,
        structured_json_path=structured_archive.record.relative_path,
    )
    return GitHubDocumentExtractionResult(snapshot=snapshot, document=document, detail=detail)


def _extract_detail(payload: dict[str, object]) -> GitHubDetailExtraction:
    if "issue" in payload:
        return extract_github_issue_detail(payload)
    if "discussion" in payload:
        return extract_github_discussion_detail(payload)
    msg = "GitHub raw payload must contain issue or discussion detail"
    raise ValueError(msg)


def _upsert_snapshot(
    session: Session,
    *,
    candidate_id: str,
    fetched: ConnectorFetchedSnapshot,
    raw_json_path: str,
) -> FetchedSnapshot:
    snapshot_id = content_sha256(
        f"github-snapshot:{candidate_id}:{fetched.source_ref.canonical_url}".encode()
    )
    snapshot = session.get(FetchedSnapshot, snapshot_id)
    if snapshot is None:
        snapshot = FetchedSnapshot(
            id=snapshot_id,
            candidate_id=candidate_id,
            fetch_mode=FetchMode.API,
            status=SnapshotStatus.SUCCESS,
            raw_json_path=raw_json_path,
            error=fetched.error,
        )
    else:
        snapshot.fetch_mode = FetchMode.API
        snapshot.status = SnapshotStatus.SUCCESS
        snapshot.raw_json_path = raw_json_path
        snapshot.error = fetched.error
    session.add(snapshot)
    session.commit()
    session.refresh(snapshot)
    return snapshot


def _upsert_document(
    session: Session,
    *,
    snapshot_id: str,
    detail: GitHubDetailExtraction,
    clean_text_path: str,
    structured_json_path: str,
) -> ExtractedDocument:
    document_id = content_sha256(f"github-document:{snapshot_id}".encode())
    document = session.get(ExtractedDocument, document_id)
    roles = _source_roles(detail)
    confidence = _confidence(detail)
    if document is None:
        document = ExtractedDocument(
            id=document_id,
            snapshot_id=snapshot_id,
            title=detail.title,
            author=detail.author,
            source_role_json=json.dumps(roles, ensure_ascii=False),
            evidence_type_json=json.dumps(detail.evidence_types, ensure_ascii=False),
            clean_text_path=clean_text_path,
            structured_json_path=structured_json_path,
            outbound_links_json=json.dumps(detail.linked_prs, ensure_ascii=False),
            entities_json=json.dumps(_entities(detail), ensure_ascii=False, sort_keys=True),
            comments_summary=_comments_summary(detail),
            extraction_confidence=confidence,
        )
    else:
        document.title = detail.title
        document.author = detail.author
        document.source_role_json = json.dumps(roles, ensure_ascii=False)
        document.evidence_type_json = json.dumps(detail.evidence_types, ensure_ascii=False)
        document.clean_text_path = clean_text_path
        document.structured_json_path = structured_json_path
        document.outbound_links_json = json.dumps(detail.linked_prs, ensure_ascii=False)
        document.entities_json = json.dumps(_entities(detail), ensure_ascii=False, sort_keys=True)
        document.comments_summary = _comments_summary(detail)
        document.extraction_confidence = confidence
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def _structured_payload(detail: GitHubDetailExtraction) -> dict[str, object]:
    payload = asdict(detail)
    payload["source_roles"] = _source_roles(detail)
    payload["entities"] = _entities(detail)
    payload["comments_summary"] = _comments_summary(detail)
    payload["extraction_confidence"] = _confidence(detail).value
    return payload


def _source_roles(detail: GitHubDetailExtraction) -> list[str]:
    roles = ["framework_user"]
    if detail.maintainer_comments:
        roles.append("open_source_maintainer")
    return roles


def _entities(detail: GitHubDetailExtraction) -> dict[str, object]:
    return {
        "item_type": detail.item_type,
        "repository": detail.repository,
        "number": detail.number,
        "workarounds": detail.workarounds,
    }


def _comments_summary(detail: GitHubDetailExtraction) -> str | None:
    if not detail.maintainer_comments:
        return None
    return "\n\n".join(detail.maintainer_comments)


def _confidence(detail: GitHubDetailExtraction) -> ExtractionConfidence:
    if detail.maintainer_comments or detail.linked_prs or detail.workarounds:
        return ExtractionConfidence.HIGH
    return ExtractionConfidence.MEDIUM
