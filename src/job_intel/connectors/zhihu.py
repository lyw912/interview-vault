import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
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

SOURCE_ID = "zhihu"
SEARCH_ENDPOINT = "https://www.zhihu.com/api/v4/search_v3"
ANSWER_DETAIL_ENDPOINT = "https://www.zhihu.com/api/v4/answers"
ARTICLE_DETAIL_ENDPOINT = "https://www.zhihu.com/api/v4/articles"
QUESTION_DETAIL_ENDPOINT = "https://www.zhihu.com/api/v4/questions"
DEFAULT_HEALTHCHECK_QUERY = "AI Agent 面试"
ZHIHU_COOKIE_ENV = "JOB_INTEL_ZHIHU_COOKIE"
ZHIHU_USER_AGENT_ENV = "JOB_INTEL_ZHIHU_USER_AGENT"
ZHIHU_COOKIE_FILE = "zhihu.cookie"
ZHIHU_HEADERS_FILE = "zhihu.headers"
PLATFORM_ITEM_PATTERN = re.compile(r"^(?P<item_type>answer|article|question):(?P<id>[^:]+)$")


@dataclass(frozen=True)
class ZhihuAuthConfig:
    cookie: str | None = None
    user_agent: str = "job-intel-local/0.1"
    headers: dict[str, str] | None = None

    @property
    def has_auth(self) -> bool:
        return bool(self.headers) or (self.cookie is not None and self.cookie.strip() != "")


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
        headers: dict[str, str] | None = None,
    ) -> None:
        client_headers = dict(headers) if headers else {"User-Agent": user_agent}
        if cookie:
            client_headers["Cookie"] = cookie
        self._owns_client = client is None
        self.client = client or httpx.Client(headers=client_headers, timeout=10.0)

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

        payload = _json_response_or_error(response, context="search")
        return normalize_search_v3_payload(payload)

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot:
        detail_url = _detail_url_from_ref(ref)
        if detail_url is None:
            raise ZhihuConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "Zhihu source ref must include answer/article/question platform id",
            )
        try:
            response = self.client.get(detail_url)
        except httpx.TimeoutException as exc:
            raise ZhihuConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise ZhihuConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        payload = _json_response_or_error(response, context="detail")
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
        if self._owns_client and "Cookie" not in self.client.headers:
            return ConnectorHealth(
                source_id=SOURCE_ID,
                status=ConnectorStatus.DEGRADED,
                checked_at=datetime.now(UTC),
                message=(
                    "Live Zhihu healthcheck requires external cookie/header configuration"
                ),
            )
        try:
            results = self.search(
                SearchQuery(
                    query_text=DEFAULT_HEALTHCHECK_QUERY,
                    source_id=SOURCE_ID,
                    limit=1,
                )
            )
        except ZhihuConnectorError as exc:
            status = ConnectorStatus.UNAVAILABLE
            if exc.error_code in {
                ConnectorErrorCode.AUTH_REQUIRED,
                ConnectorErrorCode.BLOCKED_OR_CAPTCHA,
                ConnectorErrorCode.RATE_LIMITED,
            }:
                status = ConnectorStatus.DEGRADED
            return ConnectorHealth(
                source_id=SOURCE_ID,
                status=status,
                checked_at=datetime.now(UTC),
                message=f"{exc.error_code}: {exc.message}",
            )
        return ConnectorHealth(
            source_id=SOURCE_ID,
            status=ConnectorStatus.OK,
            checked_at=datetime.now(UTC),
            message=f"Zhihu search reachable; normalized {len(results)} result(s)",
        )


def load_zhihu_auth_config(
    *,
    secrets_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> ZhihuAuthConfig:
    raw_env = env or os.environ
    user_agent = raw_env.get(ZHIHU_USER_AGENT_ENV, "job-intel-local/0.1").strip()
    cookie = raw_env.get(ZHIHU_COOKIE_ENV)
    if cookie and cookie.strip():
        return ZhihuAuthConfig(cookie=cookie.strip(), user_agent=user_agent)
    if secrets_dir is None:
        return ZhihuAuthConfig(user_agent=user_agent)

    header_file = secrets_dir / ZHIHU_HEADERS_FILE
    if header_file.exists():
        headers = _read_header_file(header_file)
        file_cookie = headers.get("cookie")
        file_user_agent = headers.get("user-agent")
        return ZhihuAuthConfig(
            cookie=file_cookie.strip() if file_cookie and file_cookie.strip() else None,
            user_agent=file_user_agent.strip() if file_user_agent else user_agent,
            headers=_canonical_request_headers(headers, default_user_agent=user_agent),
        )

    cookie_file = secrets_dir / ZHIHU_COOKIE_FILE
    if cookie_file.exists():
        file_cookie = cookie_file.read_text(encoding="utf-8").strip()
        return ZhihuAuthConfig(
            cookie=file_cookie if file_cookie else None,
            user_agent=user_agent,
        )

    return ZhihuAuthConfig(user_agent=user_agent)


def build_zhihu_connector_from_config(
    *,
    secrets_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> ZhihuConnector:
    config = load_zhihu_auth_config(secrets_dir=secrets_dir, env=env)
    return ZhihuConnector(
        cookie=config.cookie,
        user_agent=config.user_agent,
        headers=config.headers,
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


def build_detail_url(item_type: str, item_id: str) -> str:
    endpoint_by_type = {
        "answer": ANSWER_DETAIL_ENDPOINT,
        "article": ARTICLE_DETAIL_ENDPOINT,
        "question": QUESTION_DETAIL_ENDPOINT,
    }
    endpoint = endpoint_by_type.get(item_type)
    if endpoint is None:
        msg = f"unsupported Zhihu detail item type: {item_type}"
        raise ValueError(msg)
    return f"{endpoint}/{item_id}"


def _detail_url_from_ref(ref: SourceRef) -> str | None:
    platform_item_id = _string_or_none(ref.platform_item_id)
    if platform_item_id is None:
        return None
    match = PLATFORM_ITEM_PATTERN.match(platform_item_id)
    if match is None:
        return None
    return build_detail_url(match.group("item_type"), match.group("id"))


def _json_response_or_error(response: httpx.Response, *, context: str) -> dict[str, Any]:
    if response.status_code in {401, 403}:
        raise ZhihuConnectorError(
            ConnectorErrorCode.AUTH_REQUIRED,
            f"Zhihu {context} returned HTTP {response.status_code}",
        )
    if response.status_code == 404:
        raise ZhihuConnectorError(
            ConnectorErrorCode.NOT_FOUND,
            f"Zhihu {context} returned HTTP 404",
        )
    if response.status_code == 429:
        raise ZhihuConnectorError(
            ConnectorErrorCode.RATE_LIMITED,
            f"Zhihu {context} returned HTTP 429",
        )
    if response.status_code >= 500:
        raise ZhihuConnectorError(
            ConnectorErrorCode.SERVER_ERROR,
            f"Zhihu {context} returned HTTP {response.status_code}",
        )
    payload = response.json()
    if not isinstance(payload, dict):
        raise ZhihuConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            f"Zhihu {context} payload is not JSON object",
        )
    error = payload.get("error")
    if isinstance(error, dict):
        code = str(error.get("code") or "")
        message = str(error.get("message") or f"Zhihu {context} API error")
        if code == "40362":
            raise ZhihuConnectorError(ConnectorErrorCode.BLOCKED_OR_CAPTCHA, message)
        raise ZhihuConnectorError(ConnectorErrorCode.SERVER_ERROR, message)
    return payload


def _read_header_file(path: Path) -> dict[str, str]:
    headers: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        key, separator, value = stripped.partition(":")
        if not separator:
            continue
        headers[key.strip().lower()] = value.strip()
    return headers


def _canonical_request_headers(
    headers: dict[str, str],
    *,
    default_user_agent: str,
) -> dict[str, str]:
    canonical: dict[str, str] = {"User-Agent": default_user_agent}
    for key, value in headers.items():
        if not value:
            continue
        canonical[_canonical_header_name(key)] = value
    return canonical


def _canonical_header_name(key: str) -> str:
    return "-".join(part.capitalize() for part in key.split("-"))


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


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _int_or_none(value: object) -> int | None:
    if value is None or not isinstance(value, int | str | float):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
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
                    "comment_count": _int_or_none(
                        raw_object.get("comment_count")
                        or raw_object.get("commentCount")
                        or raw_object.get("answer_count")
                    ),
                    "vote_count": _int_or_none(
                        raw_object.get("voteup_count")
                        or raw_object.get("vote_count")
                        or raw_object.get("upvote_count")
                    ),
                    "favorite_count": _int_or_none(
                        raw_object.get("favorite_count")
                        or raw_object.get("favlists_count")
                        or raw_object.get("bookmark_count")
                    ),
                    "raw": raw_object,
                },
            )
        )
    return results
