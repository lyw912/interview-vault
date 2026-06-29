import json
from dataclasses import dataclass
from pathlib import Path

from sqlmodel import Session, select

from job_intel.archive.writer import write_archive_blob
from job_intel.db.models import (
    AuthMode,
    Candidate,
    CandidateNextAction,
    DiscoveryResult,
    GeneratedBy,
    Level,
    PriorityTier,
    Query,
    QueryType,
    Source,
    SourceType,
    content_sha256,
    utc_now,
)

MANUAL_SOURCE_ID = "manual"


@dataclass(frozen=True)
class ManualImportInput:
    url: str
    title: str
    source_text: str
    snippet: str = ""
    author: str | None = None


@dataclass(frozen=True)
class ManualImportResult:
    source: Source
    query: Query
    discovery_result: DiscoveryResult
    candidate: Candidate
    created_candidate: bool


def canonicalize_url(url: str) -> str:
    stripped = url.strip()
    if not stripped:
        msg = "manual import URL must not be empty"
        raise ValueError(msg)
    return stripped


def candidate_dedupe_key(canonical_url: str) -> str:
    return f"url:{content_sha256(canonical_url.encode())}"


def ensure_manual_source(session: Session) -> Source:
    source = session.get(Source, MANUAL_SOURCE_ID)
    if source is not None:
        return source

    source = Source(
        id=MANUAL_SOURCE_ID,
        name="Manual import",
        type=SourceType.PLATFORM,
        connector="manual",
        auth_mode=AuthMode.NONE,
        default_priority=Level.MEDIUM,
        risk_level=Level.LOW,
        notes="User-provided URL/source text. No network fetch.",
    )
    session.add(source)
    session.commit()
    session.refresh(source)
    return source


def import_manual_item(
    session: Session,
    *,
    data_dir: Path,
    item: ManualImportInput,
) -> ManualImportResult:
    source = ensure_manual_source(session)
    canonical_url = canonicalize_url(item.url)
    dedupe_key = candidate_dedupe_key(canonical_url)
    existing_candidate = session.exec(
        select(Candidate).where(Candidate.dedupe_key == dedupe_key)
    ).one_or_none()

    query_id = content_sha256(f"manual-query:{canonical_url}".encode())
    query = session.get(Query, query_id)
    if query is None:
        query = Query(
            id=query_id,
            source_id=source.id,
            provider="manual",
            query_text=canonical_url,
            query_type=QueryType.WEB,
            generated_by=GeneratedBy.USER,
        )
        session.add(query)
        session.commit()
        session.refresh(query)

    payload = {
        "url": canonical_url,
        "title": item.title,
        "snippet": item.snippet,
        "author": item.author,
        "source_text": item.source_text,
        "imported_at": utc_now().isoformat(),
    }
    archived = write_archive_blob(
        session,
        data_dir=data_dir,
        content=json.dumps(payload, ensure_ascii=False, sort_keys=True).encode(),
        media_type="application/json",
    )

    discovery_id = content_sha256(f"manual-discovery:{canonical_url}".encode())
    discovery = session.get(DiscoveryResult, discovery_id)
    if discovery is None:
        discovery = DiscoveryResult(
            id=discovery_id,
            source_id=source.id,
            query_id=query.id,
            canonical_url=canonical_url,
            title=item.title,
            snippet=item.snippet,
            author=item.author,
            raw_payload_path=archived.record.relative_path,
        )
        session.add(discovery)
    else:
        discovery.title = item.title
        discovery.snippet = item.snippet
        discovery.author = item.author
        discovery.raw_payload_path = archived.record.relative_path
    session.commit()
    session.refresh(discovery)

    if existing_candidate is not None:
        return ManualImportResult(
            source=source,
            query=query,
            discovery_result=discovery,
            candidate=existing_candidate,
            created_candidate=False,
        )

    candidate = Candidate(
        id=content_sha256(f"manual-candidate:{canonical_url}".encode()),
        discovery_result_id=discovery.id,
        dedupe_key=dedupe_key,
        priority_tier=PriorityTier.P3,
        next_action=CandidateNextAction.ARCHIVE_ONLY,
    )
    session.add(candidate)
    session.commit()
    session.refresh(candidate)
    return ManualImportResult(
        source=source,
        query=query,
        discovery_result=discovery,
        candidate=candidate,
        created_candidate=True,
    )
