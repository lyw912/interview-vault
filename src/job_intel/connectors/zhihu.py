from datetime import UTC, datetime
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

SOURCE_ID = "zhihu"
SEARCH_ENDPOINT = "https://www.zhihu.com/api/v4/search_v3"


class ZhihuConnectorError(RuntimeError):
    def __init__(self, error_code: ConnectorErrorCode, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message


class ZhihuConnector:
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
        cookie: str | None = None,
        user_agent: str = "job-intel-local/0.1",
    ) -> None:
        headers = {"User-Agent": user_agent}
        if cookie:
            headers["Cookie"] = cookie
        self._owns_client = client is None
        self.client = client or httpx.Client(headers=headers, timeout=10.0)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def search(self, query: SearchQuery) -> list[DiscoveryResult]:
        params = {
            "gk_version": "gz-gaokao",
            "t": "general",
            "q": query.query_text,
            "correction": "1",
            "offset": "0",
            "limit": str(query.limit),
            "filter_fields": "",
            "lc_idx": "0",
            "show_all_topics": "0",
            "search_source": "Filter",
            "time_interval": "",
            "sort": "",
            "vertical": "",
        }
        try:
            response = self.client.get(SEARCH_ENDPOINT, params=params)
        except httpx.TimeoutException as exc:
            raise ZhihuConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise ZhihuConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc

        if response.status_code in {401, 403}:
            raise ZhihuConnectorError(
                ConnectorErrorCode.AUTH_REQUIRED,
                f"Zhihu search returned HTTP {response.status_code}",
            )
        if response.status_code == 429:
            raise ZhihuConnectorError(
                ConnectorErrorCode.RATE_LIMITED,
                "Zhihu search returned HTTP 429",
            )
        if response.status_code >= 500:
            raise ZhihuConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                f"Zhihu search returned HTTP {response.status_code}",
            )

        payload = response.json()
        if isinstance(payload, dict):
            error = payload.get("error")
            if isinstance(error, dict):
                code = str(error.get("code") or "")
                message = str(error.get("message") or "Zhihu API error")
                if code == "40362":
                    raise ZhihuConnectorError(ConnectorErrorCode.BLOCKED_OR_CAPTCHA, message)
                raise ZhihuConnectorError(ConnectorErrorCode.SERVER_ERROR, message)
            return normalize_search_v3_payload(payload)
        raise ZhihuConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "Zhihu search payload is not JSON object",
        )

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot:
        return FetchedSnapshot(
            source_ref=ref,
            fetch_mode="unsupported",
            status="unsupported",
            error="Zhihu detail fetch is not implemented in this slice",
        )

    def fetch_comments(self, ref: SourceRef, policy: CommentPolicy) -> CommentSnapshot:
        return CommentSnapshot(source_ref=ref, comments=[], partial=True)

    def normalize(self, raw: Any) -> NormalizedSourceItem:
        if not isinstance(raw, dict):
            raise ZhihuConnectorError(ConnectorErrorCode.SCHEMA_CHANGED, "raw item must be object")
        title = _title(raw)
        if title is None:
            raise ZhihuConnectorError(ConnectorErrorCode.PARSE_EMPTY, "missing title")
        return NormalizedSourceItem(
            source_ref=SourceRef(
                source_id=SOURCE_ID,
                canonical_url=str(raw.get("url") or ""),
                platform_item_id=f"{_item_type(raw)}:{_item_id(raw)}",
            ),
            title=title,
            text=str(raw.get("content") or raw.get("excerpt") or ""),
            metadata=raw,
        )

    def healthcheck(self) -> ConnectorHealth:
        return ConnectorHealth(
            source_id=SOURCE_ID,
            status=ConnectorStatus.DEGRADED,
            checked_at=datetime.now(UTC),
            message="Live Zhihu healthcheck requires external cookie/header configuration",
        )


def build_search_url(query_text: str, *, limit: int = 20, offset: int = 0) -> str:
    params = {
        "gk_version": "gz-gaokao",
        "t": "general",
        "q": query_text,
        "correction": "1",
        "offset": str(offset),
        "limit": str(limit),
        "filter_fields": "",
        "lc_idx": "0",
        "show_all_topics": "0",
        "search_source": "Filter",
        "time_interval": "",
        "sort": "",
        "vertical": "",
    }
    return f"{SEARCH_ENDPOINT}?{urlencode(params)}"


def _item_type(raw_object: dict[str, Any]) -> str:
    return str(raw_object.get("type") or "")


def _item_id(raw_object: dict[str, Any]) -> str | None:
    raw_id = raw_object.get("id")
    if raw_id is None:
        return None
    return str(raw_id)


def _author_name(raw_object: dict[str, Any]) -> str | None:
    author = raw_object.get("author")
    if not isinstance(author, dict):
        return None
    name = author.get("name")
    return str(name) if name else None


def _title(raw_object: dict[str, Any]) -> str | None:
    item_type = _item_type(raw_object)
    if item_type == "answer":
        question = raw_object.get("question")
        if isinstance(question, dict) and question.get("title"):
            return str(question["title"])
    for key in ("title", "name"):
        if raw_object.get(key):
            return str(raw_object[key])
    return None


def _created_at(raw_object: dict[str, Any]) -> datetime | None:
    timestamp = raw_object.get("created_time", raw_object.get("created"))
    if timestamp is None:
        return None
    try:
        return datetime.fromtimestamp(int(timestamp), UTC)
    except (TypeError, ValueError, OSError):
        return None


def normalize_search_v3_payload(payload: dict[str, Any]) -> list[DiscoveryResult]:
    raw_items = payload.get("data")
    if not isinstance(raw_items, list):
        return []

    results: list[DiscoveryResult] = []
    for raw_item in raw_items:
        if not isinstance(raw_item, dict):
            continue
        raw_object = raw_item.get("object")
        if not isinstance(raw_object, dict):
            continue

        item_type = _item_type(raw_object)
        if item_type not in {"answer", "article", "question"}:
            continue
        item_id = _item_id(raw_object)
        title = _title(raw_object)
        canonical_url = raw_object.get("url")
        if item_id is None or title is None or not canonical_url:
            continue

        results.append(
            DiscoveryResult(
                source_id=SOURCE_ID,
                title=title,
                canonical_url=str(canonical_url),
                snippet=str(raw_object.get("excerpt") or raw_object.get("excerpt_title") or ""),
                author=_author_name(raw_object),
                published_at=_created_at(raw_object),
                raw_payload={
                    "platform_item_id": f"{item_type}:{item_id}",
                    "item_type": item_type,
                    "raw": raw_object,
                },
            )
        )
    return results
