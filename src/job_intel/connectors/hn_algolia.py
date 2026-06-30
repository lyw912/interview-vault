import re
from dataclasses import dataclass
from datetime import datetime
from html import unescape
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

SOURCE_ID = "hn_algolia"
HN_ALGOLIA_API_BASE = "https://hn.algolia.com/api/v1"
HN_SEARCH_ENDPOINT = f"{HN_ALGOLIA_API_BASE}/search"
HN_SEARCH_BY_DATE_ENDPOINT = f"{HN_ALGOLIA_API_BASE}/search_by_date"
HN_ITEM_ENDPOINT = f"{HN_ALGOLIA_API_BASE}/items"
HN_ITEM_WEB_BASE = "https://news.ycombinator.com/item"
DEFAULT_TAGS = "story"


@dataclass(frozen=True)
class HnAlgoliaConnectorError(RuntimeError):
    error_code: ConnectorErrorCode
    message: str


class HnAlgoliaConnector:
    source_id = SOURCE_ID
    capabilities = {
        ConnectorCapability.SEARCH,
        ConnectorCapability.FETCH_DETAIL,
        ConnectorCapability.FETCH_COMMENTS,
        ConnectorCapability.NORMALIZE,
    }

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        user_agent: str = "job-intel-local/0.1",
        search_by_date: bool = False,
        tags: str = DEFAULT_TAGS,
    ) -> None:
        self._owns_client = client is None
        self.client = client or httpx.Client(headers={"User-Agent": user_agent}, timeout=10.0)
        self.search_by_date = search_by_date
        self.tags = tags

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def search(self, query: SearchQuery) -> list[DiscoveryResult]:
        endpoint = HN_SEARCH_BY_DATE_ENDPOINT if self.search_by_date else HN_SEARCH_ENDPOINT
        try:
            response = self.client.get(
                endpoint,
                params=_search_params(query.query_text, limit=query.limit, tags=self.tags),
            )
        except httpx.TimeoutException as exc:
            raise HnAlgoliaConnectorError(
                ConnectorErrorCode.NETWORK_TIMEOUT,
                str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise HnAlgoliaConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                str(exc),
            ) from exc
        payload = _json_response_or_error(response)
        return normalize_search_payload(payload)

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot:
        item_id = _item_id_from_ref(ref)
        if item_id is None:
            raise HnAlgoliaConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "HN Algolia ref must include hn_algolia:<item_id>",
            )
        try:
            response = self.client.get(f"{HN_ITEM_ENDPOINT}/{item_id}")
        except httpx.TimeoutException as exc:
            raise HnAlgoliaConnectorError(
                ConnectorErrorCode.NETWORK_TIMEOUT,
                str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise HnAlgoliaConnectorError(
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
        snapshot = self.fetch_detail(ref)
        if not isinstance(snapshot.raw_payload, dict):
            return CommentSnapshot(source_ref=ref, comments=[], partial=True)
        comments = flatten_item_comments(snapshot.raw_payload, limit=policy.top_n)
        return CommentSnapshot(
            source_ref=ref,
            comments=comments,
            partial=len(comments) >= policy.top_n,
        )

    def normalize(self, raw: Any) -> NormalizedSourceItem:
        if not isinstance(raw, dict):
            raise HnAlgoliaConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "raw item must be object",
            )
        result = _normalize_hit(raw)
        if result is None or result.raw_payload is None:
            raise HnAlgoliaConnectorError(
                ConnectorErrorCode.PARSE_EMPTY,
                "missing HN Algolia item fields",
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
                SearchQuery(source_id=SOURCE_ID, query_text="agent eval", limit=1)
            )
        except HnAlgoliaConnectorError as exc:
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
            message=f"HN Algolia search reachable; normalized {len(results)} result(s)",
        )


def build_hn_search_url(
    query_text: str,
    *,
    limit: int = 20,
    page: int = 0,
    tags: str = DEFAULT_TAGS,
    search_by_date: bool = False,
) -> str:
    endpoint = HN_SEARCH_BY_DATE_ENDPOINT if search_by_date else HN_SEARCH_ENDPOINT
    params = _search_params(query_text, limit=limit, page=page, tags=tags)
    return f"{endpoint}?{urlencode(params)}"


def normalize_search_payload(payload: object) -> list[DiscoveryResult]:
    if not isinstance(payload, dict):
        raise HnAlgoliaConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "HN Algolia search payload is not JSON object",
        )
    hits = payload.get("hits")
    if not isinstance(hits, list):
        return []
    results: list[DiscoveryResult] = []
    for item in hits:
        if not isinstance(item, dict):
            continue
        result = _normalize_hit(item)
        if result is not None:
            results.append(result)
    return results


def flatten_item_comments(payload: object, *, limit: int = 20) -> list[dict[str, Any]]:
    if not isinstance(payload, dict):
        raise HnAlgoliaConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "HN Algolia item payload is not JSON object",
        )
    comments: list[dict[str, Any]] = []
    children = payload.get("children")
    if not isinstance(children, list):
        return comments
    for child in children:
        _append_comment(child, comments, limit=limit, depth=0)
        if len(comments) >= limit:
            break
    return comments


def _search_params(
    query_text: str,
    *,
    limit: int,
    page: int = 0,
    tags: str = DEFAULT_TAGS,
) -> dict[str, str]:
    return {
        "query": query_text,
        "tags": tags,
        "hitsPerPage": str(limit),
        "page": str(page),
    }


def _json_response_or_error(response: httpx.Response) -> dict[str, Any]:
    if response.status_code in {401, 403}:
        raise HnAlgoliaConnectorError(
            ConnectorErrorCode.AUTH_REQUIRED,
            f"HN Algolia returned HTTP {response.status_code}",
        )
    if response.status_code == 404:
        raise HnAlgoliaConnectorError(
            ConnectorErrorCode.NOT_FOUND,
            "HN Algolia returned HTTP 404",
        )
    if response.status_code == 429:
        raise HnAlgoliaConnectorError(
            ConnectorErrorCode.RATE_LIMITED,
            "HN Algolia returned HTTP 429",
        )
    if response.status_code >= 500:
        raise HnAlgoliaConnectorError(
            ConnectorErrorCode.SERVER_ERROR,
            f"HN Algolia returned HTTP {response.status_code}",
        )
    try:
        payload = response.json()
    except ValueError as exc:
        raise HnAlgoliaConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "HN Algolia response is not JSON",
        ) from exc
    if not isinstance(payload, dict):
        raise HnAlgoliaConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "HN Algolia payload is not JSON object",
        )
    return payload


def _normalize_hit(item: dict[str, Any]) -> DiscoveryResult | None:
    item_id = _string_or_none(item.get("objectID") or item.get("id"))
    title = _string_or_none(item.get("title") or item.get("story_title"))
    text = _clean_html(
        _string_or_none(item.get("story_text") or item.get("comment_text") or item.get("text"))
    )
    if item_id is None or title is None:
        return None
    canonical_url = (
        _string_or_none(item.get("url") or item.get("story_url"))
        or _hn_item_url(item_id)
    )
    story_id = _int_or_none(item.get("story_id")) or _int_or_none(item_id)
    child_ids = _int_list(item.get("children"))
    tags = _string_list(item.get("_tags"))
    return DiscoveryResult(
        source_id=SOURCE_ID,
        title=title,
        canonical_url=canonical_url,
        snippet=text or "",
        author=_string_or_none(item.get("author")),
        published_at=_parse_datetime(_string_or_none(item.get("created_at"))),
        raw_payload={
            "platform_item_id": f"hn_algolia:{item_id}",
            "item_type": _item_type(tags),
            "object_id": item_id,
            "story_id": story_id,
            "hn_url": _hn_item_url(item_id),
            "external_url": _string_or_none(item.get("url") or item.get("story_url")),
            "points": _int_or_none(item.get("points")),
            "num_comments": _int_or_none(item.get("num_comments")),
            "vote_count": _int_or_none(item.get("points")),
            "comment_count": _int_or_none(item.get("num_comments")),
            "created_at": _string_or_none(item.get("created_at")),
            "created_at_i": _int_or_none(item.get("created_at_i")),
            "tags": tags,
            "child_ids": child_ids,
        },
    )


def _append_comment(
    item: object,
    comments: list[dict[str, Any]],
    *,
    limit: int,
    depth: int,
) -> None:
    if len(comments) >= limit or not isinstance(item, dict):
        return
    item_id = _int_or_none(item.get("id"))
    text = _clean_html(_string_or_none(item.get("text")))
    if item_id is not None and text:
        comments.append(
            {
                "id": item_id,
                "author": _string_or_none(item.get("author")),
                "text": text,
                "created_at": _string_or_none(item.get("created_at")),
                "points": _int_or_none(item.get("points")),
                "parent_id": _int_or_none(item.get("parent_id")),
                "depth": depth,
            }
        )
    children = item.get("children")
    if not isinstance(children, list):
        return
    for child in children:
        if len(comments) >= limit:
            break
        _append_comment(child, comments, limit=limit, depth=depth + 1)


def _hn_item_url(item_id: str) -> str:
    return f"{HN_ITEM_WEB_BASE}?id={item_id}"


def _item_type(tags: list[str]) -> str:
    for tag in tags:
        if tag in {"story", "comment", "poll", "pollopt", "ask_hn", "show_hn"}:
            return tag
    return "unknown"


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    strings: list[str] = []
    for item in value:
        text = _string_or_none(item)
        if text:
            strings.append(text)
    return strings


def _int_or_none(value: object) -> int | None:
    if not isinstance(value, int | str | float):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _int_list(value: object) -> list[int]:
    if not isinstance(value, list):
        return []
    items: list[int] = []
    for item in value:
        int_value = _int_or_none(item)
        if int_value is not None:
            items.append(int_value)
    return items


def _parse_datetime(value: str | None) -> datetime | None:
    if value is None:
        return None
    normalized = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def _clean_html(value: str | None) -> str | None:
    if value is None:
        return None
    without_tags = re.sub(r"<[^>]+>", " ", value)
    text = unescape(without_tags)
    return " ".join(text.split())


def _item_id_from_ref(ref: SourceRef) -> str | None:
    platform_item_id = ref.platform_item_id
    if platform_item_id and platform_item_id.startswith("hn_algolia:"):
        return platform_item_id.split(":", 1)[1]
    return None
