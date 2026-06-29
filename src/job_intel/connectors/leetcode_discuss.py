from datetime import UTC, datetime
from typing import Any

from job_intel.connectors.base import DiscoveryResult

SOURCE_ID = "leetcode_discuss"
BASE_URL = "https://leetcode.com"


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
                    "comment_count": _int_or_none(topic.get("numComments")),
                    "view_count": _int_or_none(topic.get("viewCount")),
                    "raw": topic,
                },
            )
        )
    return results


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
        for key in ("articles", "topics", "nodes", "items"):
            value = data.get(key)
            if isinstance(value, list):
                return value
    for key in ("articles", "topics", "nodes", "items"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    return []


def _item_id(topic: dict[str, Any]) -> str | None:
    for key in ("uuid", "id", "topicId", "articleId"):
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
        return f"{BASE_URL}/discuss/interview-experience/{item_id}/{slug}"
    return None


def _snippet(topic: dict[str, Any]) -> str:
    for key in ("summary", "excerpt", "contentPreview", "description"):
        value = _string_or_none(topic.get(key))
        if value:
            return value
    return ""


def _author_name(topic: dict[str, Any]) -> str | None:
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
            value = _string_or_none(tag.get("name") or tag.get("slug"))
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
