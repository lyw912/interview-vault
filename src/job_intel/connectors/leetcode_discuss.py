import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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
from job_intel.security.secrets import read_header_file as read_secret_header_file
from job_intel.security.secrets import read_secret_text

SOURCE_ID = "leetcode_discuss"
BASE_URL = "https://leetcode.cn"
GRAPHQL_ENDPOINT = "https://leetcode.cn/graphql/"
DEFAULT_HEALTHCHECK_QUERY = "后端 面经"
LEETCODE_COOKIE_ENV = "JOB_INTEL_LEETCODE_COOKIE"
LEETCODE_USER_AGENT_ENV = "JOB_INTEL_LEETCODE_USER_AGENT"
LEETCODE_COOKIE_FILE = "leetcode.cookie"
LEETCODE_HEADERS_FILE = "leetcode.headers"
PLATFORM_ITEM_PATTERN = re.compile(r"^topic:(?P<id>[^:]+)$")
DISCUSS_URL_PATTERN = re.compile(
    r"^https://leetcode\.(?:cn|com)/discuss/interview-experience/(?P<id>[^/]+)(?:/.*)?$"
)
DISCUSS_POST_URL_PATTERN = re.compile(
    r"^https://leetcode\.(?:cn|com)/discuss/post/(?P<id>[^/]+)(?:/.*)?$"
)


@dataclass(frozen=True)
class LeetCodeAuthConfig:
    cookie: str | None = None
    user_agent: str = "job-intel-local/0.1"
    headers: dict[str, str] | None = None

    @property
    def has_auth(self) -> bool:
        return bool(self.headers) or (self.cookie is not None and self.cookie.strip() != "")


class LeetCodeDiscussConnectorError(RuntimeError):
    def __init__(self, error_code: ConnectorErrorCode, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message


class LeetCodeDiscussConnector:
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
                GRAPHQL_ENDPOINT,
                json=build_discuss_search_graphql_payload(
                    query.query_text,
                    limit=query.limit,
                ),
            )
        except httpx.TimeoutException as exc:
            raise LeetCodeDiscussConnectorError(
                ConnectorErrorCode.NETWORK_TIMEOUT,
                str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise LeetCodeDiscussConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                str(exc),
            ) from exc

        payload = _json_response_or_error(response)
        errors = payload.get("errors")
        if isinstance(errors, list) and errors:
            message = _graphql_error_message(errors)
            raise LeetCodeDiscussConnectorError(_graphql_error_code(message), message)
        return normalize_discuss_topics_payload(payload)

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot:
        topic_id = _topic_id_from_ref(ref)
        if topic_id is None:
            raise LeetCodeDiscussConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "LeetCode Discuss source ref must include topic platform id or canonical URL",
            )
        try:
            response = self.client.post(
                GRAPHQL_ENDPOINT,
                json=build_discuss_detail_graphql_payload(topic_id),
            )
        except httpx.TimeoutException as exc:
            raise LeetCodeDiscussConnectorError(
                ConnectorErrorCode.NETWORK_TIMEOUT,
                str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise LeetCodeDiscussConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                str(exc),
            ) from exc
        payload = _json_response_or_error(response)
        errors = payload.get("errors")
        if isinstance(errors, list) and errors:
            message = _graphql_error_message(errors)
            raise LeetCodeDiscussConnectorError(
                _graphql_error_code(message),
                message,
            )
        detail = _detail_article(payload)
        return FetchedSnapshot(
            source_ref=ref,
            fetch_mode="api",
            status="success",
            raw_payload=detail,
        )

    def fetch_comments(self, ref: SourceRef, policy: CommentPolicy) -> CommentSnapshot:
        return CommentSnapshot(source_ref=ref, comments=[], partial=True)

    def normalize(self, raw: Any) -> NormalizedSourceItem:
        if not isinstance(raw, dict):
            raise LeetCodeDiscussConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "raw item must be object",
            )
        item_id = _item_id(raw)
        title = _string_or_none(raw.get("title"))
        canonical_url = _canonical_url(raw)
        if item_id is None or title is None or canonical_url is None:
            raise LeetCodeDiscussConnectorError(
                ConnectorErrorCode.PARSE_EMPTY,
                "missing core fields",
            )
        return NormalizedSourceItem(
            source_ref=SourceRef(
                source_id=SOURCE_ID,
                canonical_url=canonical_url,
                platform_item_id=f"topic:{item_id}",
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
                message=(
                    "Live LeetCode Discuss healthcheck requires external cookie/header "
                    "configuration"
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
        except LeetCodeDiscussConnectorError as exc:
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
            message=f"LeetCode Discuss search reachable; normalized {len(results)} result(s)",
        )


def build_discuss_search_graphql_payload(query_text: str, *, limit: int = 20) -> dict[str, Any]:
    return {
        "operationName": "discussPostItems",
        "variables": {
            "isFeatured": False,
            "query": query_text,
            "tags": [],
            "sortType": "HOTTEST",
            "pageNum": 0,
        },
        "query": (
            "query discussPostItems($subjectSlug: String, $isFeatured: Boolean!, "
            "$query: String, $pageNum: Int, $tags: [String!], "
            "$sortType: CircleSortTypeEnum) { "
            "qaQuestionList(subjectSlug: $subjectSlug, isFeatured: $isFeatured, "
            "query: $query, pageNum: $pageNum, filterTagSlugs: $tags, "
            "sortType: $sortType) { totalNum pageSize nodes { topicId uuid slug title summary "
            "hitCount numAnswers createdAt updatedAt identifier resourceType articleType "
            "tags { name nameTranslated slug tagType } "
            "contentAuthor { username userSlug realName } } } }"
        ),
    }


def build_discuss_detail_graphql_payload(topic_id: str) -> dict[str, Any]:
    return {
        "operationName": "ugcArticleDiscussionArticle",
        "variables": {"id": topic_id},
        "query": (
            "query ugcArticleDiscussionArticle($id: ID!) { "
            "ugcArticleDiscussionArticle(id: $id) { "
            "uuid id title slug content contentMarkdown body author { username } "
            "createdAt updatedAt tags numComments viewCount url } }"
        ),
    }


def load_leetcode_auth_config(
    *,
    secrets_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> LeetCodeAuthConfig:
    raw_env = env or os.environ
    user_agent = raw_env.get(LEETCODE_USER_AGENT_ENV, "job-intel-local/0.1").strip()
    cookie = raw_env.get(LEETCODE_COOKIE_ENV)
    if cookie and cookie.strip():
        return LeetCodeAuthConfig(cookie=cookie.strip(), user_agent=user_agent)
    if secrets_dir is None:
        return LeetCodeAuthConfig(user_agent=user_agent)

    header_file = secrets_dir / LEETCODE_HEADERS_FILE
    if header_file.exists():
        headers = _read_header_file(header_file)
        file_cookie = headers.get("cookie")
        file_user_agent = headers.get("user-agent")
        return LeetCodeAuthConfig(
            cookie=file_cookie.strip() if file_cookie and file_cookie.strip() else None,
            user_agent=file_user_agent.strip() if file_user_agent else user_agent,
            headers=_canonical_request_headers(headers, default_user_agent=user_agent),
        )

    cookie_file = secrets_dir / LEETCODE_COOKIE_FILE
    if cookie_file.exists():
        file_cookie = read_secret_text(cookie_file)
        return LeetCodeAuthConfig(
            cookie=file_cookie if file_cookie else None,
            user_agent=user_agent,
        )

    return LeetCodeAuthConfig(user_agent=user_agent)


def build_leetcode_discuss_connector_from_config(
    *,
    secrets_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> LeetCodeDiscussConnector:
    config = load_leetcode_auth_config(secrets_dir=secrets_dir, env=env)
    return LeetCodeDiscussConnector(
        cookie=config.cookie,
        user_agent=config.user_agent,
        headers=config.headers,
    )


def normalize_discuss_topics_payload(payload: dict[str, Any]) -> list[DiscoveryResult]:
    topics = _extract_topics(payload)
    results: list[DiscoveryResult] = []
    for topic in topics:
        if not isinstance(topic, dict):
            continue
        if _is_noise_topic(topic):
            continue

        item_id = _item_id(topic)
        title = _string_or_none(topic.get("title"))
        canonical_url = _canonical_url(topic)
        snippet = _snippet(topic)
        if item_id is None or title is None or canonical_url is None or not snippet:
            continue

        results.append(
            DiscoveryResult(
                source_id=SOURCE_ID,
                title=title,
                canonical_url=canonical_url,
                snippet=snippet,
                author=_author_name(topic),
                published_at=_created_at(topic),
                raw_payload={
                    "platform_item_id": f"topic:{item_id}",
                    "item_type": "topic",
                    "tags": _tags(topic),
                    "comment_count": _int_or_none(
                        topic.get("numComments") or topic.get("numAnswers")
                    ),
                    "view_count": _int_or_none(topic.get("viewCount") or topic.get("hitCount")),
                    "raw": topic,
                },
            )
        )
    return results


def _topic_id_from_ref(ref: SourceRef) -> str | None:
    platform_item_id = _string_or_none(ref.platform_item_id)
    if platform_item_id:
        match = PLATFORM_ITEM_PATTERN.match(platform_item_id)
        if match is not None:
            return match.group("id")
    match = DISCUSS_URL_PATTERN.match(ref.canonical_url)
    if match is not None:
        return match.group("id")
    match = DISCUSS_POST_URL_PATTERN.match(ref.canonical_url)
    if match is not None:
        return match.group("id")
    return None


def _json_response_or_error(response: httpx.Response) -> dict[str, Any]:
    if response.status_code in {401, 403}:
        raise LeetCodeDiscussConnectorError(
            ConnectorErrorCode.AUTH_REQUIRED,
            f"LeetCode Discuss returned HTTP {response.status_code}",
        )
    if response.status_code == 404:
        raise LeetCodeDiscussConnectorError(
            ConnectorErrorCode.NOT_FOUND,
            "LeetCode Discuss returned HTTP 404",
        )
    if response.status_code == 429:
        raise LeetCodeDiscussConnectorError(
            ConnectorErrorCode.RATE_LIMITED,
            "LeetCode Discuss returned HTTP 429",
        )
    if response.status_code >= 500:
        raise LeetCodeDiscussConnectorError(
            ConnectorErrorCode.SERVER_ERROR,
            f"LeetCode Discuss returned HTTP {response.status_code}",
        )
    payload = response.json()
    if not isinstance(payload, dict):
        raise LeetCodeDiscussConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "LeetCode Discuss payload is not JSON object",
        )
    return payload


def _detail_article(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data")
    if not isinstance(data, dict):
        raise LeetCodeDiscussConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "LeetCode Discuss detail payload is missing data",
        )
    for key in ("ugcArticleDiscussionArticle", "article", "topic"):
        value = data.get(key)
        if value is None and key in data:
            raise LeetCodeDiscussConnectorError(
                ConnectorErrorCode.NOT_FOUND,
                "LeetCode Discuss detail article not found",
            )
        if isinstance(value, dict):
            return value
    raise LeetCodeDiscussConnectorError(
        ConnectorErrorCode.SCHEMA_CHANGED,
        "LeetCode Discuss detail payload is missing article",
    )


def _extract_topics(payload: dict[str, Any]) -> list[Any]:
    data = payload.get("data")
    if isinstance(data, dict):
        article_container = data.get("ugcArticleDiscussionArticles") or data.get(
            "discussionArticles"
        )
        if isinstance(article_container, dict):
            articles = article_container.get("articles") or article_container.get("nodes")
            if isinstance(articles, list):
                return articles
        qa_question_list = data.get("qaQuestionList")
        if isinstance(qa_question_list, dict):
            nodes = qa_question_list.get("nodes")
            if isinstance(nodes, list):
                return nodes
        for key in ("articles", "topics", "nodes", "items"):
            value = data.get(key)
            if isinstance(value, list):
                return value
    for key in ("articles", "topics", "nodes", "items"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    return []


def _graphql_error_message(errors: list[Any]) -> str:
    first = errors[0]
    if isinstance(first, dict):
        message = first.get("message")
        if message:
            return str(message)
    return "LeetCode Discuss GraphQL error"


def _graphql_error_code(message: str) -> ConnectorErrorCode:
    lowered = message.lower()
    if any(
        keyword in lowered
        for keyword in (
            "blocked",
            "captcha",
            "verification",
            "verify you are human",
            "human verification",
            "风控",
            "验证码",
            "滑块",
            "真人",
            "人机",
            "安全验证",
        )
    ):
        return ConnectorErrorCode.BLOCKED_OR_CAPTCHA
    if any(keyword in lowered for keyword in ("login", "sign in", "register", "登录", "注册")):
        return ConnectorErrorCode.AUTH_REQUIRED
    if "cannot query field" in lowered:
        return ConnectorErrorCode.SCHEMA_CHANGED
    return ConnectorErrorCode.SERVER_ERROR


def _read_header_file(path: Path) -> dict[str, str]:
    return read_secret_header_file(path)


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


def _item_id(topic: dict[str, Any]) -> str | None:
    for key in ("topicId", "uuid", "id", "articleId"):
        value = topic.get(key)
        if value is not None:
            return str(value)
    return None


def _canonical_url(topic: dict[str, Any]) -> str | None:
    raw_url = _string_or_none(topic.get("url") or topic.get("link"))
    if raw_url:
        if raw_url.startswith("http://") or raw_url.startswith("https://"):
            return raw_url
        return f"{BASE_URL}{raw_url}"
    slug = _string_or_none(topic.get("slug"))
    item_id = _item_id(topic)
    if slug and item_id:
        if "topicId" in topic:
            return f"{BASE_URL}/discuss/post/{item_id}/{slug}/"
        return f"{BASE_URL}/discuss/interview-experience/{item_id}/{slug}"
    return None


def _snippet(topic: dict[str, Any]) -> str:
    for key in ("summary", "excerpt", "contentPreview", "description"):
        value = _string_or_none(topic.get(key))
        if value:
            return value
    return ""


def _author_name(topic: dict[str, Any]) -> str | None:
    content_author = topic.get("contentAuthor")
    if isinstance(content_author, dict):
        return _string_or_none(
            content_author.get("username")
            or content_author.get("realName")
            or content_author.get("userSlug")
        )
    author = topic.get("author")
    if isinstance(author, dict):
        return _string_or_none(author.get("username") or author.get("realName"))
    return _string_or_none(topic.get("authorUsername") or topic.get("username"))


def _created_at(topic: dict[str, Any]) -> datetime | None:
    raw_time = topic.get("createdAt") or topic.get("created_at") or topic.get("date")
    if raw_time is None:
        return None
    if isinstance(raw_time, str):
        try:
            return datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
        except ValueError:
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


def _tags(topic: dict[str, Any]) -> list[str]:
    raw_tags = topic.get("tags")
    if not isinstance(raw_tags, list):
        return []
    tags: list[str] = []
    for tag in raw_tags:
        if isinstance(tag, dict):
            value = _string_or_none(tag.get("nameTranslated") or tag.get("name") or tag.get("slug"))
        else:
            value = _string_or_none(tag)
        if value:
            tags.append(value)
    return tags


def _is_noise_topic(topic: dict[str, Any]) -> bool:
    text = f"{topic.get('title') or ''} {_snippet(topic)}".lower()
    noise_keywords = ("paid", "course", "bootcamp", "discount", "guaranteed offer")
    return any(keyword in text for keyword in noise_keywords)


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
