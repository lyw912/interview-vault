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

SOURCE_ID = "papers_with_code"
PAPERS_WITH_CODE_API_BASE = "https://paperswithcode.com/api/v1"
PAPERS_ENDPOINT = f"{PAPERS_WITH_CODE_API_BASE}/papers/"


@dataclass(frozen=True)
class PapersWithCodeConnectorError(RuntimeError):
    error_code: ConnectorErrorCode
    message: str


class PapersWithCodeConnector:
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
        user_agent: str = "job-intel-local/0.1",
    ) -> None:
        self._owns_client = client is None
        self.client = client or httpx.Client(headers={"User-Agent": user_agent}, timeout=10.0)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def search(self, query: SearchQuery) -> list[DiscoveryResult]:
        try:
            response = self.client.get(
                PAPERS_ENDPOINT,
                params=_search_params(query.query_text, limit=query.limit),
            )
        except httpx.TimeoutException as exc:
            raise PapersWithCodeConnectorError(
                ConnectorErrorCode.NETWORK_TIMEOUT,
                str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise PapersWithCodeConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                str(exc),
            ) from exc
        payload = _json_response_or_error(response)
        return normalize_papers_payload(payload)

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot:
        paper_id = _paper_id_from_ref(ref)
        if paper_id is None:
            raise PapersWithCodeConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "Papers with Code ref must include papers_with_code:<paper_id>",
            )
        try:
            response = self.client.get(f"{PAPERS_ENDPOINT}{paper_id}/")
        except httpx.TimeoutException as exc:
            raise PapersWithCodeConnectorError(
                ConnectorErrorCode.NETWORK_TIMEOUT,
                str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise PapersWithCodeConnectorError(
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
            raise PapersWithCodeConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "raw item must be object",
            )
        result = _normalize_paper(raw)
        if result is None or result.raw_payload is None:
            raise PapersWithCodeConnectorError(
                ConnectorErrorCode.PARSE_EMPTY,
                "missing Papers with Code paper fields",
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
        except PapersWithCodeConnectorError as exc:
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
            message=f"Papers with Code search reachable; normalized {len(results)} result(s)",
        )


def build_papers_search_url(query_text: str, *, limit: int = 20, page: int = 1) -> str:
    params = _search_params(query_text, limit=limit, page=page)
    return f"{PAPERS_ENDPOINT}?{urlencode(params)}"


def normalize_papers_payload(payload: object) -> list[DiscoveryResult]:
    if not isinstance(payload, dict):
        raise PapersWithCodeConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "Papers with Code payload is not JSON object",
        )
    data = payload.get("results", payload.get("data"))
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


def _search_params(query_text: str, *, limit: int, page: int = 1) -> dict[str, str]:
    return {
        "q": query_text,
        "page": str(page),
        "items_per_page": str(limit),
    }


def _json_response_or_error(response: httpx.Response) -> dict[str, Any]:
    if response.status_code in {301, 302, 307, 308}:
        location = response.headers.get("location", "")
        if "huggingface.co/papers" in location:
            raise PapersWithCodeConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "Papers with Code API redirects to Hugging Face Papers",
            )
        raise PapersWithCodeConnectorError(
            ConnectorErrorCode.UNSUPPORTED,
            f"Papers with Code API returned redirect HTTP {response.status_code}",
        )
    if response.status_code in {401, 403}:
        raise PapersWithCodeConnectorError(
            ConnectorErrorCode.AUTH_REQUIRED,
            f"Papers with Code returned HTTP {response.status_code}",
        )
    if response.status_code == 404:
        raise PapersWithCodeConnectorError(
            ConnectorErrorCode.NOT_FOUND,
            "Papers with Code returned HTTP 404",
        )
    if response.status_code == 429:
        raise PapersWithCodeConnectorError(
            ConnectorErrorCode.RATE_LIMITED,
            "Papers with Code returned HTTP 429",
        )
    if response.status_code >= 500:
        raise PapersWithCodeConnectorError(
            ConnectorErrorCode.SERVER_ERROR,
            f"Papers with Code returned HTTP {response.status_code}",
        )
    try:
        payload = response.json()
    except ValueError as exc:
        raise PapersWithCodeConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "Papers with Code response is not JSON",
        ) from exc
    if not isinstance(payload, dict):
        raise PapersWithCodeConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "Papers with Code payload is not JSON object",
        )
    return payload


def _normalize_paper(item: dict[str, Any]) -> DiscoveryResult | None:
    paper_id = _string_or_none(item.get("id") or item.get("paper_id"))
    title = _string_or_none(item.get("title"))
    abstract = _string_or_none(item.get("abstract"))
    if paper_id is None or title is None or abstract is None:
        return None
    repositories = _repositories(item.get("repositories") or item.get("code"))
    max_stars = _max_repository_stars(repositories)
    tasks = _named_objects(item.get("tasks"))
    methods = _named_objects(item.get("methods"))
    datasets = _named_objects(item.get("datasets"))
    results = _named_objects(item.get("results"))
    canonical_url = (
        _string_or_none(item.get("url"))
        or _string_or_none(item.get("paper_url"))
        or f"https://paperswithcode.com/paper/{paper_id}"
    )
    authors = _authors(item.get("authors"))
    return DiscoveryResult(
        source_id=SOURCE_ID,
        title=title,
        canonical_url=canonical_url,
        snippet=abstract,
        author=", ".join(authors) if authors else None,
        published_at=_parse_date(
            _string_or_none(item.get("published") or item.get("published_date") or item.get("date"))
        ),
        raw_payload={
            "platform_item_id": f"papers_with_code:{paper_id}",
            "item_type": "paper_code_metadata",
            "paper_id": paper_id,
            "arxiv_id": _string_or_none(item.get("arxiv_id")),
            "paper_url": _string_or_none(item.get("paper_url")),
            "authors": authors,
            "published_date": _string_or_none(
                item.get("published") or item.get("published_date") or item.get("date")
            ),
            "tasks": tasks,
            "methods": methods,
            "datasets": datasets,
            "results": results,
            "repositories": repositories,
            "repository_urls": [
                repository["url"] for repository in repositories if repository.get("url")
            ],
            "stars": max_stars,
            "vote_count": max_stars,
        },
    )


def _authors(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    authors: list[str] = []
    for item in value:
        if isinstance(item, str):
            name = _string_or_none(item)
        elif isinstance(item, dict):
            name = _string_or_none(item.get("name") or item.get("full_name"))
        else:
            name = None
        if name:
            authors.append(name)
    return authors


def _named_objects(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    objects: list[dict[str, Any]] = []
    for item in value:
        if isinstance(item, str):
            objects.append({"name": item})
        elif isinstance(item, dict):
            name = _string_or_none(item.get("name") or item.get("full_name"))
            item_id = _string_or_none(item.get("id"))
            url = _string_or_none(item.get("url"))
            if name or item_id or url:
                objects.append({"id": item_id, "name": name, "url": url})
    return objects


def _repositories(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    repositories: list[dict[str, Any]] = []
    for item in value:
        if isinstance(item, str):
            url = _string_or_none(item)
            if url:
                repositories.append({"url": url})
            continue
        if not isinstance(item, dict):
            continue
        url = _string_or_none(item.get("url") or item.get("github_url"))
        name = _string_or_none(item.get("name"))
        owner = _string_or_none(item.get("owner"))
        framework = _string_or_none(item.get("framework"))
        stars = _int_or_none(item.get("stars"))
        if url or name or owner:
            repositories.append(
                {
                    "url": url,
                    "owner": owner,
                    "name": name,
                    "framework": framework,
                    "stars": stars,
                }
            )
    return repositories


def _max_repository_stars(repositories: list[dict[str, Any]]) -> int | None:
    stars = [
        value
        for repository in repositories
        if isinstance((value := repository.get("stars")), int)
    ]
    return max(stars) if stars else None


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
    if platform_item_id and platform_item_id.startswith("papers_with_code:"):
        return platform_item_id.split(":", 1)[1]
    return None
