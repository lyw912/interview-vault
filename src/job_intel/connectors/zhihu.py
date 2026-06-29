from datetime import UTC, datetime
from typing import Any

from job_intel.connectors.base import DiscoveryResult

SOURCE_ID = "zhihu"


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
