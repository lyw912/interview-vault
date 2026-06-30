from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import urlencode

import httpx

from job_intel.connectors.base import (
    CommentPolicy,
    CommentSnapshot,
    ConnectorCapability,
    ConnectorHealth,
    ConnectorStatus,
    DiscoveryResult,
    FetchedSnapshot,
    NormalizedSourceItem,
    SearchQuery,
    SourceRef,
)
from job_intel.db.models import ConnectorErrorCode

SOURCE_ID = "semantic_scholar"
GRAPH_PAPER_SEARCH_ENDPOINT = "https://api.semanticscholar.org/graph/v1/paper/search"
GRAPH_PAPER_ENDPOINT = "https://api.semanticscholar.org/graph/v1/paper"
DEFAULT_FIELDS = (
    "paperId,url,title,abstract,authors,year,venue,publicationDate,citationCount,"
    "influentialCitationCount,externalIds,openAccessPdf"
)


@dataclass(frozen=True)
class SemanticScholarConnectorError(RuntimeError):
    error_code: ConnectorErrorCode
    message: str


class SemanticScholarConnector:
    source_id = SOURCE_ID
    capabilities = {
        ConnectorCapability.SEARCH,
        ConnectorCapability.FETCH_DETAIL,
        ConnectorCapability.NORMALIZE,
    }

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        api_key: str | None = None,
        user_agent: str = "job-intel-local/0.1",
    ) -> None:
        headers = {"User-Agent": user_agent}
        if api_key:
            headers["x-api-key"] = api_key
        self._owns_client = client is None
        self.client = client or httpx.Client(headers=headers, timeout=10.0)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def search(self, query: SearchQuery) -> list[DiscoveryResult]:
        try:
            response = self.client.get(
                GRAPH_PAPER_SEARCH_ENDPOINT,
                params=_search_params(query.query_text, limit=query.limit),
            )
        except httpx.TimeoutException as exc:
            raise SemanticScholarConnectorError(
                ConnectorErrorCode.NETWORK_TIMEOUT,
                str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise SemanticScholarConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                str(exc),
            ) from exc
        payload = _json_response_or_error(response)
        return normalize_paper_search_payload(payload)

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot:
        paper_id = _paper_id_from_ref(ref)
        if paper_id is None:
            raise SemanticScholarConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "Semantic Scholar ref must include semantic_scholar:<paper_id>",
            )
        try:
            response = self.client.get(
                f"{GRAPH_PAPER_ENDPOINT}/{paper_id}",
                params={"fields": DEFAULT_FIELDS},
            )
        except httpx.TimeoutException as exc:
            raise SemanticScholarConnectorError(
                ConnectorErrorCode.NETWORK_TIMEOUT,
                str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise SemanticScholarConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                str(exc),
            ) from exc
        payload = _json_response_or_error(response)
        return FetchedSnapshot(
            source_ref=ref,
            fetch_mode="api",
            status="success",
            raw_payload=payload,
        )

    def fetch_comments(self, ref: SourceRef, policy: CommentPolicy) -> CommentSnapshot:
        return CommentSnapshot(source_ref=ref, comments=[], partial=True)

    def normalize(self, raw: Any) -> NormalizedSourceItem:
        if not isinstance(raw, dict):
            raise SemanticScholarConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "raw item must be object",
            )
        result = _normalize_paper(raw)
        if result is None or result.raw_payload is None:
            raise SemanticScholarConnectorError(
                ConnectorErrorCode.PARSE_EMPTY,
                "missing Semantic Scholar paper fields",
            )
        return NormalizedSourceItem(
            source_ref=SourceRef(
                source_id=SOURCE_ID,
                canonical_url=result.canonical_url,
                platform_item_id=str(result.raw_payload["platform_item_id"]),
            ),
            title=result.title,
            text=result.snippet,
            metadata=result.raw_payload,
        )

    def healthcheck(self) -> ConnectorHealth:
        try:
            results = self.search(
                SearchQuery(source_id=SOURCE_ID, query_text="agent evaluation", limit=1)
            )
        except SemanticScholarConnectorError as exc:
            return ConnectorHealth(
                source_id=SOURCE_ID,
                status=ConnectorStatus.UNAVAILABLE,
                checked_at=datetime.now().astimezone(),
                message=f"{exc.error_code}: {exc.message}",
            )
        return ConnectorHealth(
            source_id=SOURCE_ID,
            status=ConnectorStatus.OK,
            checked_at=datetime.now().astimezone(),
            message=f"Semantic Scholar search reachable; normalized {len(results)} result(s)",
        )


def build_paper_search_url(query_text: str, *, limit: int = 20, offset: int = 0) -> str:
    params = _search_params(query_text, limit=limit, offset=offset)
    return f"{GRAPH_PAPER_SEARCH_ENDPOINT}?{urlencode(params)}"


def normalize_paper_search_payload(payload: object) -> list[DiscoveryResult]:
    if not isinstance(payload, dict):
        raise SemanticScholarConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "Semantic Scholar search payload is not JSON object",
        )
    data = payload.get("data")
    if not isinstance(data, list):
        return []
    results: list[DiscoveryResult] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        result = _normalize_paper(item)
        if result is not None:
            results.append(result)
    return results


def _search_params(query_text: str, *, limit: int, offset: int = 0) -> dict[str, str]:
    return {
        "query": query_text,
        "limit": str(limit),
        "offset": str(offset),
        "fields": DEFAULT_FIELDS,
    }


def _json_response_or_error(response: httpx.Response) -> dict[str, Any]:
    if response.status_code in {401, 403}:
        raise SemanticScholarConnectorError(
            ConnectorErrorCode.AUTH_REQUIRED,
            f"Semantic Scholar returned HTTP {response.status_code}",
        )
    if response.status_code == 404:
        raise SemanticScholarConnectorError(
            ConnectorErrorCode.NOT_FOUND,
            "Semantic Scholar returned HTTP 404",
        )
    if response.status_code == 429:
        raise SemanticScholarConnectorError(
            ConnectorErrorCode.RATE_LIMITED,
            "Semantic Scholar returned HTTP 429",
        )
    if response.status_code >= 500:
        raise SemanticScholarConnectorError(
            ConnectorErrorCode.SERVER_ERROR,
            f"Semantic Scholar returned HTTP {response.status_code}",
        )
    payload = response.json()
    if not isinstance(payload, dict):
        raise SemanticScholarConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "Semantic Scholar payload is not JSON object",
        )
    return payload


def _normalize_paper(item: dict[str, Any]) -> DiscoveryResult | None:
    paper_id = _string_or_none(item.get("paperId"))
    title = _string_or_none(item.get("title"))
    abstract = _string_or_none(item.get("abstract"))
    if paper_id is None or title is None or abstract is None:
        return None
    external_ids = _dict_field(item.get("externalIds"))
    open_access_pdf = _dict_field(item.get("openAccessPdf"))
    canonical_url = _string_or_none(item.get("url")) or (
        f"https://www.semanticscholar.org/paper/{paper_id}"
    )
    authors = _authors(item.get("authors"))
    return DiscoveryResult(
        source_id=SOURCE_ID,
        title=title,
        canonical_url=canonical_url,
        snippet=abstract,
        author=", ".join(authors) if authors else None,
        published_at=_parse_date(_string_or_none(item.get("publicationDate"))),
        raw_payload={
            "platform_item_id": f"semantic_scholar:{paper_id}",
            "item_type": "paper",
            "paper_id": paper_id,
            "corpus_id": item.get("corpusId"),
            "authors": authors,
            "year": item.get("year"),
            "venue": _string_or_none(item.get("venue")),
            "publication_date": _string_or_none(item.get("publicationDate")),
            "citation_count": _int_or_none(item.get("citationCount")),
            "influential_citation_count": _int_or_none(item.get("influentialCitationCount")),
            "vote_count": _int_or_none(item.get("citationCount")),
            "external_ids": external_ids,
            "open_access_pdf_url": _string_or_none(open_access_pdf.get("url")),
        },
    )


def _authors(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    authors: list[str] = []
    for item in value:
        if isinstance(item, dict):
            name = _string_or_none(item.get("name"))
            if name:
                authors.append(name)
    return authors


def _dict_field(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _int_or_none(value: object) -> int | None:
    if not isinstance(value, int | str | float):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_date(value: str | None) -> datetime | None:
    if value is None:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _paper_id_from_ref(ref: SourceRef) -> str | None:
    platform_item_id = ref.platform_item_id
    if platform_item_id and platform_item_id.startswith("semantic_scholar:"):
        return platform_item_id.split(":", 1)[1]
    return None
