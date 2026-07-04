import os
import re
from dataclasses import dataclass
from datetime import datetime
from html import unescape
from pathlib import Path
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
from job_intel.security.secrets import read_secret_text

SOURCE_ID = "cnblogs"
CNBLOGS_OPENAPI_BASE = "https://api.cnblogs.com"
CNBLOGS_SEARCH_ENDPOINT = f"{CNBLOGS_OPENAPI_BASE}/api/ZzkDocuments"
CNBLOGS_POST_ENDPOINT = f"{CNBLOGS_OPENAPI_BASE}/api/blogposts"
CNBLOGS_TOKEN_ENV = "JOB_INTEL_CNBLOGS_TOKEN"
CNBLOGS_TOKEN_FILE = "cnblogs.token"


@dataclass(frozen=True)
class CnblogsAuthConfig:
    token: str | None = None
    user_agent: str = "job-intel-local/0.1"

    @property
    def has_auth(self) -> bool:
        return self.token is not None and self.token.strip() != ""


@dataclass(frozen=True)
class CnblogsConnectorError(RuntimeError):
    error_code: ConnectorErrorCode
    message: str


class CnblogsConnector:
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
        access_token: str | None = None,
        user_agent: str = "job-intel-local/0.1",
    ) -> None:
        headers = {"User-Agent": user_agent}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        self._owns_client = client is None
        self.client = client or httpx.Client(headers=headers, timeout=10.0)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def search(self, query: SearchQuery) -> list[DiscoveryResult]:
        try:
            response = self.client.get(
                CNBLOGS_SEARCH_ENDPOINT,
                params=_search_params(query.query_text, limit=query.limit),
            )
        except httpx.TimeoutException as exc:
            raise CnblogsConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise CnblogsConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        payload = _json_response_or_error(response)
        return normalize_search_payload(payload)

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot:
        post_id = _post_id_from_ref(ref)
        if post_id is None:
            raise CnblogsConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "Cnblogs ref must include cnblogs:<post_id>",
            )
        try:
            response = self.client.get(f"{CNBLOGS_POST_ENDPOINT}/{post_id}")
        except httpx.TimeoutException as exc:
            raise CnblogsConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise CnblogsConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        payload = _json_response_or_error(response)
        if not isinstance(payload, dict):
            raise CnblogsConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "Cnblogs detail payload is not JSON object",
            )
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
            raise CnblogsConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "raw item must be object",
            )
        result = _normalize_post(raw)
        if result is None or result.raw_payload is None:
            raise CnblogsConnectorError(
                ConnectorErrorCode.PARSE_EMPTY,
                "missing Cnblogs post fields",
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
        if self._owns_client and "Authorization" not in self.client.headers:
            return ConnectorHealth(
                source_id=SOURCE_ID,
                status=ConnectorStatus.DEGRADED,
                checked_at=datetime.now().astimezone(),
                message="Live Cnblogs healthcheck may require external token configuration",
            )
        try:
            results = self.search(SearchQuery(source_id=SOURCE_ID, query_text="Go GC", limit=1))
        except CnblogsConnectorError as exc:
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
            message=f"Cnblogs search reachable; normalized {len(results)} result(s)",
        )


def load_cnblogs_auth_config(
    *,
    secrets_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> CnblogsAuthConfig:
    raw_env = env or os.environ
    token = raw_env.get(CNBLOGS_TOKEN_ENV)
    if token and token.strip():
        return CnblogsAuthConfig(token=token.strip())
    if secrets_dir is None:
        return CnblogsAuthConfig()
    token_file = secrets_dir / CNBLOGS_TOKEN_FILE
    if token_file.exists():
        file_token = read_secret_text(token_file)
        return CnblogsAuthConfig(token=file_token if file_token else None)
    return CnblogsAuthConfig()


def build_cnblogs_connector_from_config(
    *,
    secrets_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> CnblogsConnector:
    config = load_cnblogs_auth_config(secrets_dir=secrets_dir, env=env)
    return CnblogsConnector(access_token=config.token, user_agent=config.user_agent)


def build_cnblogs_search_url(query_text: str, *, limit: int = 20, page: int = 1) -> str:
    params = _search_params(query_text, limit=limit, page=page)
    return f"{CNBLOGS_SEARCH_ENDPOINT}?{urlencode(params)}"


def normalize_search_payload(payload: object) -> list[DiscoveryResult]:
    if not isinstance(payload, dict | list):
        raise CnblogsConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "Cnblogs search payload is not JSON object or array",
        )
    data = payload if isinstance(payload, list) else _search_items(payload)
    if not isinstance(data, list):
        return []
    results: list[DiscoveryResult] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        result = _normalize_post(item)
        if result is not None:
            results.append(result)
    return results


def _search_items(payload: dict[str, Any]) -> object:
    for key in ("results", "data", "items", "documents"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    return []


def _search_params(query_text: str, *, limit: int, page: int = 1) -> dict[str, str]:
    return {
        "keyWords": query_text,
        "pageIndex": str(page),
        "pageSize": str(limit),
    }


def _json_response_or_error(response: httpx.Response) -> dict[str, Any] | list[Any]:
    if response.status_code in {401, 403}:
        raise CnblogsConnectorError(
            ConnectorErrorCode.AUTH_REQUIRED,
            f"Cnblogs returned HTTP {response.status_code}",
        )
    if response.status_code == 404:
        raise CnblogsConnectorError(
            ConnectorErrorCode.NOT_FOUND,
            "Cnblogs returned HTTP 404",
        )
    if response.status_code == 429:
        raise CnblogsConnectorError(
            ConnectorErrorCode.RATE_LIMITED,
            "Cnblogs returned HTTP 429",
        )
    if response.status_code >= 500:
        raise CnblogsConnectorError(
            ConnectorErrorCode.SERVER_ERROR,
            f"Cnblogs returned HTTP {response.status_code}",
        )
    try:
        payload = response.json()
    except ValueError as exc:
        raise CnblogsConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "Cnblogs response is not JSON",
        ) from exc
    if not isinstance(payload, dict | list):
        raise CnblogsConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "Cnblogs payload is not JSON object or array",
        )
    return payload


def _normalize_post(item: dict[str, Any]) -> DiscoveryResult | None:
    post_id = _string_or_none(
        item.get("Id") or item.get("id") or item.get("PostId") or item.get("post_id")
    )
    title = _clean_html(_string_or_none(item.get("Title") or item.get("title")))
    summary = _clean_html(
        _string_or_none(
            item.get("Summary")
            or item.get("summary")
            or item.get("Description")
            or item.get("description")
            or item.get("Content")
            or item.get("content")
        )
    )
    url = _string_or_none(
        item.get("Url") or item.get("url") or item.get("Link") or item.get("link")
    )
    if post_id is None or title is None or url is None:
        return None
    author = _string_or_none(
        item.get("Author")
        or item.get("author")
        or item.get("UserName")
        or item.get("user_name")
        or item.get("BlogUserName")
        or item.get("blog_user_name")
    )
    blog_name = _string_or_none(
        item.get("BlogName") or item.get("blog_name") or item.get("BlogApp")
    )
    published = _string_or_none(
        item.get("PostDate")
        or item.get("post_date")
        or item.get("DateAdded")
        or item.get("date_added")
        or item.get("Published")
        or item.get("published")
    )
    tags = _tags(item.get("Tags") or item.get("tags"))
    categories = _tags(item.get("Categories") or item.get("categories"))
    return DiscoveryResult(
        source_id=SOURCE_ID,
        title=title,
        canonical_url=url,
        snippet=summary or "",
        author=author,
        published_at=_parse_datetime(published),
        raw_payload={
            "platform_item_id": f"cnblogs:{post_id}",
            "item_type": "engineering_blog",
            "post_id": post_id,
            "blog_name": blog_name,
            "blog_app": _string_or_none(item.get("BlogApp") or item.get("blog_app")),
            "published_at": published,
            "view_count": _int_or_none(
                item.get("ViewCount") or item.get("view_count") or item.get("views")
            ),
            "comment_count": _int_or_none(
                item.get("CommentCount") or item.get("comment_count") or item.get("comments")
            ),
            "digg_count": _int_or_none(item.get("DiggCount") or item.get("digg_count")),
            "tags": tags,
            "categories": categories,
        },
    )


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


def _tags(value: object) -> list[str]:
    if isinstance(value, str):
        return [part.strip() for part in re.split(r"[,，;；\s]+", value) if part.strip()]
    if not isinstance(value, list):
        return []
    tags: list[str] = []
    for item in value:
        if isinstance(item, dict):
            text = _string_or_none(item.get("name") or item.get("Name") or item.get("title"))
        else:
            text = _string_or_none(item)
        if text:
            tags.append(text)
    return tags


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


def _post_id_from_ref(ref: SourceRef) -> str | None:
    platform_item_id = ref.platform_item_id
    if platform_item_id and platform_item_id.startswith("cnblogs:"):
        return platform_item_id.split(":", 1)[1]
    return None
