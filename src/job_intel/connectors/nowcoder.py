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

SOURCE_ID = "nowcoder"
SEARCH_ENDPOINT = "https://gw-c.nowcoder.com/api/sparta/pc/search"
SEARCH_PAGE_URL = "https://www.nowcoder.com/search/all"
DISCUSS_DETAIL_BASE_URL = "https://www.nowcoder.com/discuss"
FEED_DETAIL_BASE_URL = "https://www.nowcoder.com/feed/main/detail"
DEFAULT_HEALTHCHECK_QUERY = "后端 面经"
NOWCODER_COOKIE_ENV = "JOB_INTEL_NOWCODER_COOKIE"
NOWCODER_USER_AGENT_ENV = "JOB_INTEL_NOWCODER_USER_AGENT"
NOWCODER_COOKIE_FILE = "nowcoder.cookie"
NOWCODER_HEADERS_FILE = "nowcoder.headers"
PLATFORM_ITEM_PATTERN = re.compile(r"^discuss:(?P<id>\d+)$")
NOWCODER_DISCUSS_URL_PATTERN = re.compile(
    r"^https://www\.nowcoder\.com/discuss/(?P<id>\d+)(?:\D.*)?$"
)
NOWCODER_FEED_URL_PATTERN = re.compile(
    r"^https://www\.nowcoder\.com/feed/main/detail/(?P<uuid>[0-9a-fA-F]+)(?:\D.*)?$"
)


@dataclass(frozen=True)
class NowcoderAuthConfig:
    cookie: str | None = None
    user_agent: str = "job-intel-local/0.1"
    headers: dict[str, str] | None = None

    @property
    def has_auth(self) -> bool:
        return bool(self.headers) or (self.cookie is not None and self.cookie.strip() != "")


class NowcoderConnectorError(RuntimeError):
    def __init__(self, error_code: ConnectorErrorCode, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message


class NowcoderConnector:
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
        try:
            response = self.client.post(
                SEARCH_ENDPOINT,
                json=build_search_payload(query.query_text),
            )
        except httpx.TimeoutException as exc:
            raise NowcoderConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise NowcoderConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc

        if response.status_code in {401, 403}:
            raise NowcoderConnectorError(
                ConnectorErrorCode.AUTH_REQUIRED,
                f"Nowcoder search returned HTTP {response.status_code}",
            )
        if response.status_code == 429:
            raise NowcoderConnectorError(
                ConnectorErrorCode.RATE_LIMITED,
                "Nowcoder search returned HTTP 429",
            )
        if response.status_code >= 500:
            raise NowcoderConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                f"Nowcoder search returned HTTP {response.status_code}",
            )

        try:
            payload = response.json()
        except ValueError as exc:
            text = response.text
            if _looks_blocked(text):
                raise NowcoderConnectorError(
                    ConnectorErrorCode.BLOCKED_OR_CAPTCHA,
                    "Nowcoder search returned blocked/captcha HTML",
                ) from exc
            raise NowcoderConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "Nowcoder search response is not JSON",
            ) from exc
        if not isinstance(payload, dict):
            raise NowcoderConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "Nowcoder search payload is not JSON object",
            )
        error_message = _extract_error_message(payload)
        if error_message:
            raise NowcoderConnectorError(_error_code_from_payload(payload), error_message)
        return normalize_discuss_search_payload(payload)

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot:
        detail_url = _detail_url_from_ref(ref)
        if detail_url is None:
            raise NowcoderConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "Nowcoder source ref must include discuss platform id or canonical URL",
            )
        try:
            response = self.client.get(detail_url)
        except httpx.TimeoutException as exc:
            raise NowcoderConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise NowcoderConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        html = _html_response_or_error(response)
        return FetchedSnapshot(
            source_ref=ref,
            fetch_mode="http_cookie",
            status="success",
            raw_payload=html,
        )

    def fetch_comments(self, ref: SourceRef, policy: CommentPolicy) -> CommentSnapshot:
        return CommentSnapshot(source_ref=ref, comments=[], partial=True)

    def normalize(self, raw: Any) -> NormalizedSourceItem:
        if not isinstance(raw, dict):
            raise NowcoderConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "raw item must be object",
            )
        item_id = _item_id(raw)
        title = _title(raw)
        canonical_url = _canonical_url(raw, item_id)
        if item_id is None or title is None or canonical_url is None:
            raise NowcoderConnectorError(ConnectorErrorCode.PARSE_EMPTY, "missing core fields")
        return NormalizedSourceItem(
            source_ref=SourceRef(
                source_id=SOURCE_ID,
                canonical_url=canonical_url,
                platform_item_id=f"discuss:{item_id}",
            ),
            title=title,
            text=_snippet(raw),
            metadata=raw,
        )

    def healthcheck(self) -> ConnectorHealth:
        if self._owns_client and "Cookie" not in self.client.headers:
            return ConnectorHealth(
                source_id=SOURCE_ID,
                status=ConnectorStatus.DEGRADED,
                checked_at=datetime.now(UTC),
                message="Live Nowcoder healthcheck requires external cookie/header configuration",
            )
        try:
            results = self.search(
                SearchQuery(
                    query_text=DEFAULT_HEALTHCHECK_QUERY,
                    source_id=SOURCE_ID,
                    limit=1,
                )
            )
        except NowcoderConnectorError as exc:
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
            message=f"Nowcoder search reachable; normalized {len(results)} result(s)",
        )


def build_search_url(query_text: str, *, limit: int = 20, page: int = 1) -> str:
    params = {
        "query": query_text,
        "type": "all",
        "page": str(page),
        "searchType": "undefined",
    }
    return f"{SEARCH_PAGE_URL}?{urlencode(params)}"


def build_search_payload(query_text: str, *, page: int = 1) -> dict[str, Any]:
    return {
        "type": "all",
        "query": query_text,
        "page": page,
        "order": "",
        "tag": [{"id": 0}],
    }


def build_discuss_detail_url(item_id: str) -> str:
    return f"{DISCUSS_DETAIL_BASE_URL}/{item_id}"


def load_nowcoder_auth_config(
    *,
    secrets_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> NowcoderAuthConfig:
    raw_env = env or os.environ
    user_agent = raw_env.get(NOWCODER_USER_AGENT_ENV, "job-intel-local/0.1").strip()
    cookie = raw_env.get(NOWCODER_COOKIE_ENV)
    if cookie and cookie.strip():
        return NowcoderAuthConfig(cookie=cookie.strip(), user_agent=user_agent)
    if secrets_dir is None:
        return NowcoderAuthConfig(user_agent=user_agent)

    header_file = secrets_dir / NOWCODER_HEADERS_FILE
    if header_file.exists():
        headers = _read_header_file(header_file)
        file_cookie = headers.get("cookie")
        file_user_agent = headers.get("user-agent")
        return NowcoderAuthConfig(
            cookie=file_cookie.strip() if file_cookie and file_cookie.strip() else None,
            user_agent=file_user_agent.strip() if file_user_agent else user_agent,
            headers=_canonical_request_headers(headers, default_user_agent=user_agent),
        )

    cookie_file = secrets_dir / NOWCODER_COOKIE_FILE
    if cookie_file.exists():
        file_cookie = cookie_file.read_text(encoding="utf-8").strip()
        return NowcoderAuthConfig(
            cookie=file_cookie if file_cookie else None,
            user_agent=user_agent,
        )

    return NowcoderAuthConfig(user_agent=user_agent)


def build_nowcoder_connector_from_config(
    *,
    secrets_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> NowcoderConnector:
    config = load_nowcoder_auth_config(secrets_dir=secrets_dir, env=env)
    return NowcoderConnector(
        cookie=config.cookie,
        user_agent=config.user_agent,
        headers=config.headers,
    )


def normalize_discuss_search_payload(payload: dict[str, Any]) -> list[DiscoveryResult]:
    records = _extract_records(payload)
    results: list[DiscoveryResult] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        if _is_noise_record(record):
            continue

        item_id = _item_id(record)
        platform_item_id = _platform_item_id(record, item_id)
        title = _title(record)
        canonical_url = _canonical_url(record, item_id)
        snippet = _snippet(record)
        if item_id is None or title is None or canonical_url is None or not snippet:
            continue

        results.append(
            DiscoveryResult(
                source_id=SOURCE_ID,
                title=title,
                canonical_url=canonical_url,
                snippet=snippet,
                author=_author_name(record),
                published_at=_published_at(record),
                raw_payload={
                    "platform_item_id": platform_item_id,
                    "item_type": _item_type(record),
                    "company": _string_or_none(record.get("company")),
                    "role": _string_or_none(record.get("job") or record.get("role")),
                    "stage": _string_or_none(record.get("stage") or record.get("round")),
                    "comment_count": _comment_count(record),
                    "view_count": _view_count(record),
                    "raw": record,
                },
            )
        )
    return results


def _detail_url_from_ref(ref: SourceRef) -> str | None:
    platform_item_id = _string_or_none(ref.platform_item_id)
    if platform_item_id:
        match = PLATFORM_ITEM_PATTERN.match(platform_item_id)
        if match is not None:
            return build_discuss_detail_url(match.group("id"))
    match = NOWCODER_DISCUSS_URL_PATTERN.match(ref.canonical_url)
    if match is not None:
        return build_discuss_detail_url(match.group("id"))
    match = NOWCODER_FEED_URL_PATTERN.match(ref.canonical_url)
    if match is not None:
        return f"{FEED_DETAIL_BASE_URL}/{match.group('uuid')}"
    return None


def _html_response_or_error(response: httpx.Response) -> str:
    if response.status_code in {401, 403}:
        raise NowcoderConnectorError(
            ConnectorErrorCode.AUTH_REQUIRED,
            f"Nowcoder detail returned HTTP {response.status_code}",
        )
    if response.status_code == 404:
        raise NowcoderConnectorError(ConnectorErrorCode.NOT_FOUND, "Nowcoder detail returned 404")
    if response.status_code == 429:
        raise NowcoderConnectorError(
            ConnectorErrorCode.RATE_LIMITED,
            "Nowcoder detail returned HTTP 429",
        )
    if response.status_code >= 500:
        raise NowcoderConnectorError(
            ConnectorErrorCode.SERVER_ERROR,
            f"Nowcoder detail returned HTTP {response.status_code}",
        )
    text = response.text
    if _looks_blocked(text):
        raise NowcoderConnectorError(
            ConnectorErrorCode.BLOCKED_OR_CAPTCHA,
            "Nowcoder detail page requires login/captcha or was blocked",
        )
    if not text.strip():
        raise NowcoderConnectorError(
            ConnectorErrorCode.PARSE_EMPTY,
            "Nowcoder detail HTML is empty",
        )
    return text


def _looks_blocked(text: str) -> bool:
    lowered = text.lower()
    return any(
        keyword in lowered or keyword in text
        for keyword in (
            "captcha",
            "blocked",
            "验证码",
            "登录后查看",
            "请登录",
            "异常访问",
        )
    )


def _extract_records(payload: dict[str, Any]) -> list[Any]:
    data = payload.get("data")
    if isinstance(data, dict):
        for key in ("records", "list", "items", "result"):
            value = data.get(key)
            if isinstance(value, list):
                return value
    if isinstance(data, list):
        return data
    for key in ("records", "list", "items"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    return []


def _extract_error_message(payload: dict[str, Any]) -> str | None:
    for key in ("error", "msg", "message"):
        value = payload.get(key)
        if isinstance(value, dict):
            message = value.get("message") or value.get("msg")
            if message:
                return str(message)
        if isinstance(value, str) and any(
            keyword in value.lower()
            for keyword in ["验证码", "登录", "异常", "blocked", "captcha", "login"]
        ):
            return value
    code = payload.get("code")
    if str(code) in {"401", "403", "429", "999"}:
        return str(payload.get("message") or payload.get("msg") or f"Nowcoder error {code}")
    return None


def _error_code_from_payload(payload: dict[str, Any]) -> ConnectorErrorCode:
    code = str(payload.get("code") or "")
    message = str(payload.get("message") or payload.get("msg") or "").lower()
    if code in {"401", "403", "999"} or "login" in message or "登录" in message:
        return ConnectorErrorCode.AUTH_REQUIRED
    if code == "429":
        return ConnectorErrorCode.RATE_LIMITED
    return ConnectorErrorCode.BLOCKED_OR_CAPTCHA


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


def _item_id(record: dict[str, Any]) -> str | None:
    for key in ("id", "discussId", "postId", "contentId"):
        raw_id = record.get(key)
        if raw_id is not None:
            return str(raw_id)
    nested = _nested_content(record)
    if nested is not None:
        item_type, content = nested
        if item_type == "feed":
            raw_uuid = content.get("uuid")
            if raw_uuid is not None:
                return str(raw_uuid)
        for key in ("id", "entityId"):
            raw_id = content.get(key)
            if raw_id is not None:
                return str(raw_id)
    data = record.get("data")
    if isinstance(data, dict):
        raw_id = data.get("contentId")
        if raw_id is not None:
            return str(raw_id)
    return None


def _title(record: dict[str, Any]) -> str | None:
    nested = _nested_content(record)
    if nested is not None:
        _, content = nested
        return _string_or_none(content.get("title") or content.get("subject"))
    return _string_or_none(record.get("title") or record.get("subject"))


def _canonical_url(record: dict[str, Any], item_id: str | None) -> str | None:
    raw_url = _string_or_none(record.get("url") or record.get("link"))
    if raw_url:
        if raw_url.startswith("http://") or raw_url.startswith("https://"):
            return raw_url
        return f"https://www.nowcoder.com{raw_url}"
    nested = _nested_content(record)
    if nested is not None and item_id:
        item_type, _ = nested
        if item_type == "feed":
            return f"{FEED_DETAIL_BASE_URL}/{item_id}"
        return f"https://www.nowcoder.com/discuss/{item_id}"
    if item_id:
        return f"https://www.nowcoder.com/discuss/{item_id}"
    return None


def _snippet(record: dict[str, Any]) -> str:
    nested = _nested_content(record)
    if nested is not None:
        _, content = nested
        for key in ("summary", "excerpt", "contentPreview", "content", "description"):
            value = _string_or_none(content.get(key))
            if value:
                return _clean_html(value)
        new_content = content.get("newContent")
        if isinstance(new_content, dict):
            text = _rich_text_parts(new_content.get("data"))
            if text:
                return text
    for key in ("summary", "excerpt", "contentPreview", "content", "description"):
        value = _string_or_none(record.get(key))
        if value:
            return _clean_html(value)
    return ""


def _author_name(record: dict[str, Any]) -> str | None:
    data = record.get("data")
    if isinstance(data, dict):
        user_brief = data.get("userBrief")
        if isinstance(user_brief, dict):
            return _string_or_none(user_brief.get("nickname") or user_brief.get("name"))
    author = record.get("author")
    if isinstance(author, dict):
        return _string_or_none(author.get("name") or author.get("nickname"))
    return _string_or_none(record.get("authorName") or record.get("nickname"))


def _published_at(record: dict[str, Any]) -> datetime | None:
    nested = _nested_content(record)
    raw_time = None
    if nested is not None:
        _, content = nested
        raw_time = content.get("publishTime") or content.get("createdAt") or content.get(
            "createTime"
        )
    if raw_time is None:
        raw_time = record.get("publishTime") or record.get("createdAt") or record.get("createTime")
    if raw_time is None:
        return None
    try:
        timestamp = int(raw_time)
    except (TypeError, ValueError):
        return None
    if timestamp > 10_000_000_000:
        timestamp = timestamp // 1000
    try:
        return datetime.fromtimestamp(timestamp, UTC)
    except (OSError, ValueError):
        return None


def _is_noise_record(record: dict[str, Any]) -> bool:
    post_type = _string_or_none(record.get("postType") or record.get("type"))
    if post_type in {"ad", "advertisement", "course"}:
        return True
    text = f"{_title(record) or ''} {_snippet(record)}"
    return any(keyword in text for keyword in ["训练营", "扫码", "限时优惠", "付费社群"])


def _nested_content(record: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    data = record.get("data")
    if not isinstance(data, dict):
        return None
    content_data = data.get("contentData")
    if isinstance(content_data, dict):
        return ("discuss", content_data)
    moment_data = data.get("momentData")
    if isinstance(moment_data, dict):
        return ("feed", moment_data)
    return None


def _platform_item_id(record: dict[str, Any], item_id: str | None) -> str | None:
    if item_id is None:
        return None
    item_type = _item_type(record)
    if item_type == "feed":
        return f"feed:{item_id}"
    return f"discuss:{item_id}"


def _item_type(record: dict[str, Any]) -> str:
    nested = _nested_content(record)
    if nested is not None:
        item_type, _ = nested
        return item_type
    return "discuss"


def _comment_count(record: dict[str, Any]) -> int | None:
    data = record.get("data")
    if isinstance(data, dict):
        frequency_data = data.get("frequencyData")
        if isinstance(frequency_data, dict):
            return _int_or_none(
                frequency_data.get("totalCommentCnt") or frequency_data.get("commentCnt")
            )
    return _int_or_none(record.get("commentCount"))


def _view_count(record: dict[str, Any]) -> int | None:
    data = record.get("data")
    if isinstance(data, dict):
        frequency_data = data.get("frequencyData")
        if isinstance(frequency_data, dict):
            return _int_or_none(frequency_data.get("viewCnt"))
    return _int_or_none(record.get("viewCount"))


def _rich_text_parts(value: object) -> str:
    if not isinstance(value, list):
        return ""
    parts: list[str] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        text = _string_or_none(item.get("text"))
        if text:
            parts.append(text)
    return _clean_html(" ".join(parts))


def _clean_html(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", value)).strip()


def _string_or_none(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _int_or_none(value: object) -> int | None:
    if value is None:
        return None
    if not isinstance(value, str | int | float):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
