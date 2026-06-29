from datetime import UTC, datetime
from typing import Any

from job_intel.connectors.base import DiscoveryResult

SOURCE_ID = "nowcoder"


def normalize_discuss_search_payload(payload: dict[str, Any]) -> list[DiscoveryResult]:
    records = _extract_records(payload)
    results: list[DiscoveryResult] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        if _is_noise_record(record):
            continue

        item_id = _item_id(record)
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
                    "platform_item_id": f"discuss:{item_id}",
                    "item_type": "discuss",
                    "company": _string_or_none(record.get("company")),
                    "role": _string_or_none(record.get("job") or record.get("role")),
                    "stage": _string_or_none(record.get("stage") or record.get("round")),
                    "comment_count": _int_or_none(record.get("commentCount")),
                    "view_count": _int_or_none(record.get("viewCount")),
                    "raw": record,
                },
            )
        )
    return results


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


def _item_id(record: dict[str, Any]) -> str | None:
    for key in ("id", "discussId", "postId", "contentId"):
        raw_id = record.get(key)
        if raw_id is not None:
            return str(raw_id)
    return None


def _title(record: dict[str, Any]) -> str | None:
    return _string_or_none(record.get("title") or record.get("subject"))


def _canonical_url(record: dict[str, Any], item_id: str | None) -> str | None:
    raw_url = _string_or_none(record.get("url") or record.get("link"))
    if raw_url:
        if raw_url.startswith("http://") or raw_url.startswith("https://"):
            return raw_url
        return f"https://www.nowcoder.com{raw_url}"
    if item_id:
        return f"https://www.nowcoder.com/discuss/{item_id}"
    return None


def _snippet(record: dict[str, Any]) -> str:
    for key in ("summary", "excerpt", "contentPreview", "content", "description"):
        value = _string_or_none(record.get(key))
        if value:
            return value
    return ""


def _author_name(record: dict[str, Any]) -> str | None:
    author = record.get("author")
    if isinstance(author, dict):
        return _string_or_none(author.get("name") or author.get("nickname"))
    return _string_or_none(record.get("authorName") or record.get("nickname"))


def _published_at(record: dict[str, Any]) -> datetime | None:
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
