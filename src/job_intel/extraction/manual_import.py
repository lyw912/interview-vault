import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from sqlmodel import Session, select

from job_intel.archive.writer import write_archive_blob
from job_intel.connectors.base import DiscoveryResult as ConnectorDiscoveryResult
from job_intel.db.models import (
    AuthMode,
    Candidate,
    CandidateNextAction,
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
from job_intel.db.models import (
    DiscoveryResult as DbDiscoveryResult,
)
from job_intel.scoring.candidate_ranking import RankedCandidate, rank_discovery_results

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
    discovery_result: DbDiscoveryResult
    candidate: Candidate
    created_candidate: bool


@dataclass(frozen=True)
class SourceImportSpec:
    source_id: str
    name: str
    connector: str
    source_type: SourceType = SourceType.PLATFORM
    auth_mode: AuthMode = AuthMode.NONE
    default_priority: Level = Level.MEDIUM
    risk_level: Level = Level.MEDIUM
    notes: str = ""


@dataclass(frozen=True)
class SourceImportItem:
    url: str
    title: str
    source_text: str
    snippet: str = ""
    author: str | None = None
    published_at: datetime | None = None
    platform_item_id: str | None = None
    original_rank: int | None = None
    raw_payload: dict[str, object] | None = None
    rank_reasons: tuple[str, ...] = ()
    ranking_signals: dict[str, object] | None = None


@dataclass(frozen=True)
class SourceImportResult:
    source: Source
    query: Query
    discovery_result: DbDiscoveryResult
    candidate: Candidate
    created_candidate: bool


@dataclass(frozen=True)
class SourceBatchImportResult:
    items: list[SourceImportResult]

    @property
    def created_count(self) -> int:
        return sum(1 for item in self.items if item.created_candidate)

    @property
    def deduped_count(self) -> int:
        return len(self.items) - self.created_count


def canonicalize_url(url: str) -> str:
    stripped = url.strip()
    if not stripped:
        msg = "import URL must not be empty"
        raise ValueError(msg)
    return stripped


def candidate_dedupe_key(canonical_url: str) -> str:
    return f"url:{content_sha256(canonical_url.encode())}"


def ensure_manual_source(session: Session) -> Source:
    return ensure_import_source(
        session,
        SourceImportSpec(
            source_id=MANUAL_SOURCE_ID,
            name="Manual import",
            connector="manual",
            auth_mode=AuthMode.NONE,
            default_priority=Level.MEDIUM,
            risk_level=Level.LOW,
            notes="User-provided URL/source text. No network fetch.",
        ),
    )


def ensure_import_source(session: Session, spec: SourceImportSpec) -> Source:
    source = session.get(Source, spec.source_id)
    if source is not None:
        return source

    source = Source(
        id=spec.source_id,
        name=spec.name,
        type=spec.source_type,
        connector=spec.connector,
        auth_mode=spec.auth_mode,
        default_priority=spec.default_priority,
        risk_level=spec.risk_level,
        notes=spec.notes,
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
    canonical_url = canonicalize_url(item.url)
    result = import_source_item(
        session,
        data_dir=data_dir,
        spec=SourceImportSpec(
            source_id=MANUAL_SOURCE_ID,
            name="Manual import",
            connector="manual",
            auth_mode=AuthMode.NONE,
            default_priority=Level.MEDIUM,
            risk_level=Level.LOW,
            notes="User-provided URL/source text. No network fetch.",
        ),
        query_text=canonical_url,
        query_type=QueryType.WEB,
        generated_by=GeneratedBy.USER,
        item=SourceImportItem(
            url=canonical_url,
            title=item.title,
            source_text=item.source_text,
            snippet=item.snippet,
            author=item.author,
        ),
    )
    return ManualImportResult(
        source=result.source,
        query=result.query,
        discovery_result=result.discovery_result,
        candidate=result.candidate,
        created_candidate=result.created_candidate,
    )


def import_source_item(
    session: Session,
    *,
    data_dir: Path,
    spec: SourceImportSpec,
    query_text: str,
    query_type: QueryType,
    generated_by: GeneratedBy,
    item: SourceImportItem,
) -> SourceImportResult:
    source = ensure_import_source(session, spec)
    canonical_url = canonicalize_url(item.url)
    dedupe_key = candidate_dedupe_key(canonical_url)
    existing_candidate = session.exec(
        select(Candidate).where(Candidate.dedupe_key == dedupe_key)
    ).one_or_none()

    query_id = content_sha256(f"{source.id}-query:{query_text}".encode())
    query = session.get(Query, query_id)
    if query is None:
        query = Query(
            id=query_id,
            source_id=source.id,
            provider=source.connector,
            query_text=query_text,
            query_type=query_type,
            generated_by=generated_by,
        )
        session.add(query)
        session.commit()
        session.refresh(query)

    payload = {
        "source_id": source.id,
        "url": canonical_url,
        "platform_item_id": item.platform_item_id,
        "title": item.title,
        "snippet": item.snippet,
        "author": item.author,
        "published_at": item.published_at.isoformat() if item.published_at else None,
        "original_rank": item.original_rank,
        "source_text": item.source_text,
        "raw_payload": item.raw_payload,
        "rank_reasons": list(item.rank_reasons),
        "ranking_signals": item.ranking_signals,
        "imported_at": utc_now().isoformat(),
    }
    archived = write_archive_blob(
        session,
        data_dir=data_dir,
        content=json.dumps(payload, ensure_ascii=False, sort_keys=True).encode(),
        media_type="application/json",
    )

    discovery_identity = item.platform_item_id or canonical_url
    discovery_id = content_sha256(f"{source.id}-discovery:{discovery_identity}".encode())
    discovery = session.get(DbDiscoveryResult, discovery_id)
    if discovery is None:
        discovery = DbDiscoveryResult(
            id=discovery_id,
            source_id=source.id,
            query_id=query.id,
            platform_item_id=item.platform_item_id,
            canonical_url=canonical_url,
            title=item.title,
            snippet=item.snippet,
            author=item.author,
            published_at=item.published_at,
            original_rank=item.original_rank,
            raw_payload_path=archived.record.relative_path,
        )
        session.add(discovery)
    else:
        discovery.query_id = query.id
        discovery.platform_item_id = item.platform_item_id
        discovery.canonical_url = canonical_url
        discovery.title = item.title
        discovery.snippet = item.snippet
        discovery.author = item.author
        discovery.published_at = item.published_at
        discovery.original_rank = item.original_rank
        discovery.raw_payload_path = archived.record.relative_path
    session.commit()
    session.refresh(discovery)

    if existing_candidate is not None:
        return SourceImportResult(
            source=source,
            query=query,
            discovery_result=discovery,
            candidate=existing_candidate,
            created_candidate=False,
        )

    candidate = Candidate(
        id=content_sha256(f"{source.id}-candidate:{canonical_url}".encode()),
        discovery_result_id=discovery.id,
        dedupe_key=dedupe_key,
        priority_tier=PriorityTier.P3,
        next_action=CandidateNextAction.ARCHIVE_ONLY,
    )
    session.add(candidate)
    session.commit()
    session.refresh(candidate)
    return SourceImportResult(
        source=source,
        query=query,
        discovery_result=discovery,
        candidate=candidate,
        created_candidate=True,
    )


def import_discovery_results(
    session: Session,
    *,
    data_dir: Path,
    spec: SourceImportSpec,
    query_text: str,
    query_type: QueryType,
    generated_by: GeneratedBy,
    results: list[ConnectorDiscoveryResult],
) -> SourceBatchImportResult:
    imported: list[SourceImportResult] = []
    ranked_results = rank_discovery_results(results)
    for ranked in ranked_results:
        result = ranked.result
        original_rank = ranked.signals.source_rank
        raw_payload = result.raw_payload or {}
        raw_platform_item_id = raw_payload.get("platform_item_id")
        imported.append(
            import_source_item(
                session,
                data_dir=data_dir,
                spec=spec,
                query_text=query_text,
                query_type=query_type,
                generated_by=generated_by,
                item=SourceImportItem(
                    url=result.canonical_url,
                    title=result.title,
                    source_text=result.snippet,
                    snippet=result.snippet,
                    author=result.author,
                    published_at=result.published_at,
                    platform_item_id=str(raw_platform_item_id) if raw_platform_item_id else None,
                    original_rank=original_rank,
                    raw_payload=raw_payload,
                    rank_reasons=ranked.reasons,
                    ranking_signals=_ranking_signals_payload(ranked),
                ),
            )
        )
    return SourceBatchImportResult(items=imported)


def _ranking_signals_payload(ranked: RankedCandidate) -> dict[str, object]:
    signals = ranked.signals
    return {
        "published_at": signals.published_at.isoformat() if signals.published_at else None,
        "comment_count": signals.comment_count,
        "view_count": signals.view_count,
        "vote_count": signals.vote_count,
        "favorite_count": signals.favorite_count,
        "source_rank": signals.source_rank,
        "keyword_hits": list(signals.keyword_hits),
        "interview_hits": list(signals.interview_hits),
        "noise_hits": list(signals.noise_hits),
        "rank_key": list(ranked.rank_key),
    }
