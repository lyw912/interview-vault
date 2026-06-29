from datetime import datetime
from typing import Any

from job_intel.connectors.base import DiscoveryResult

SOURCE_ID = "github"


def normalize_issue_search_payload(payload: dict[str, Any]) -> list[DiscoveryResult]:
    items = payload.get("items")
    if not isinstance(items, list):
        return []
    results: list[DiscoveryResult] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if _is_noise_issue(item):
            continue
        result = _normalize_issue(item)
        if result is not None:
            results.append(result)
    return results


def normalize_discussions_payload(payload: dict[str, Any]) -> list[DiscoveryResult]:
    nodes = _discussion_nodes(payload)
    results: list[DiscoveryResult] = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        result = _normalize_discussion(node)
        if result is not None:
            results.append(result)
    return results


def _normalize_issue(item: dict[str, Any]) -> DiscoveryResult | None:
    repo = _repo_from_issue(item)
    number = _int_or_none(item.get("number"))
    title = _string_or_none(item.get("title"))
    canonical_url = _string_or_none(item.get("html_url"))
    snippet = _string_or_none(item.get("body"))
    if repo is None or number is None or title is None or canonical_url is None or snippet is None:
        return None
    labels = _rest_labels(item.get("labels"))
    return DiscoveryResult(
        source_id=SOURCE_ID,
        title=title,
        canonical_url=canonical_url,
        snippet=snippet,
        author=_author_login(item.get("user")),
        published_at=_parse_datetime(item.get("created_at")),
        raw_payload={
            "platform_item_id": f"issue:{repo}#{number}",
            "item_type": "issue",
            "repository": repo,
            "number": number,
            "state": _string_or_none(item.get("state")),
            "labels": labels,
            "comment_count": _int_or_none(item.get("comments")),
            "updated_at": _string_or_none(item.get("updated_at")),
            "raw": item,
        },
    )


def _normalize_discussion(node: dict[str, Any]) -> DiscoveryResult | None:
    repository = node.get("repository")
    repo = None
    if isinstance(repository, dict):
        repo = _string_or_none(repository.get("nameWithOwner"))
    number = _int_or_none(node.get("number"))
    title = _string_or_none(node.get("title"))
    canonical_url = _string_or_none(node.get("url"))
    snippet = _string_or_none(node.get("bodyText") or node.get("body"))
    if repo is None or number is None or title is None or canonical_url is None or snippet is None:
        return None
    return DiscoveryResult(
        source_id=SOURCE_ID,
        title=title,
        canonical_url=canonical_url,
        snippet=snippet,
        author=_author_login(node.get("author")),
        published_at=_parse_datetime(node.get("createdAt")),
        raw_payload={
            "platform_item_id": f"discussion:{repo}#{number}",
            "item_type": "discussion",
            "repository": repo,
            "number": number,
            "state": "open",
            "labels": _graphql_labels(node.get("labels")),
            "comment_count": _graphql_comment_count(node.get("comments")),
            "updated_at": _string_or_none(node.get("updatedAt")),
            "raw": node,
        },
    )


def _discussion_nodes(payload: dict[str, Any]) -> list[Any]:
    data = payload.get("data")
    if not isinstance(data, dict):
        return []
    search = data.get("search")
    if isinstance(search, dict):
        nodes = search.get("nodes")
        if isinstance(nodes, list):
            return nodes
    repository = data.get("repository")
    if isinstance(repository, dict):
        discussions = repository.get("discussions")
        if isinstance(discussions, dict):
            nodes = discussions.get("nodes")
            if isinstance(nodes, list):
                return nodes
    return []


def _repo_from_issue(item: dict[str, Any]) -> str | None:
    repository = item.get("repository")
    if isinstance(repository, dict):
        full_name = _string_or_none(repository.get("full_name"))
        if full_name:
            return full_name
    repo_url = _string_or_none(item.get("repository_url"))
    if repo_url and "/repos/" in repo_url:
        return repo_url.rsplit("/repos/", 1)[1]
    return None


def _rest_labels(labels: object) -> list[str]:
    if not isinstance(labels, list):
        return []
    values: list[str] = []
    for label in labels:
        if isinstance(label, dict):
            value = _string_or_none(label.get("name"))
        else:
            value = _string_or_none(label)
        if value:
            values.append(value)
    return values


def _graphql_labels(labels: object) -> list[str]:
    if not isinstance(labels, dict):
        return []
    nodes = labels.get("nodes")
    return _rest_labels(nodes if isinstance(nodes, list) else [])


def _graphql_comment_count(comments: object) -> int | None:
    if not isinstance(comments, dict):
        return None
    return _int_or_none(comments.get("totalCount"))


def _author_login(author: object) -> str | None:
    if not isinstance(author, dict):
        return None
    return _string_or_none(author.get("login"))


def _parse_datetime(value: object) -> datetime | None:
    text = _string_or_none(value)
    if text is None:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def _is_noise_issue(item: dict[str, Any]) -> bool:
    text = f"{item.get('title') or ''} {item.get('body') or ''}".lower()
    if any(keyword in text for keyword in ("how do i install", "beginner setup")):
        return True
    return _int_or_none(item.get("comments")) == 0 and "support" in text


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
