import os
import re
from dataclasses import dataclass
from datetime import datetime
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
from job_intel.security.secrets import read_secret_text

SOURCE_ID = "github"
REST_SEARCH_ISSUES_ENDPOINT = "https://api.github.com/search/issues"
REST_REPOS_ENDPOINT = "https://api.github.com/repos"
GRAPHQL_ENDPOINT = "https://api.github.com/graphql"
DEFAULT_HEALTHCHECK_QUERY = "tool calling reliability"
GITHUB_TOKEN_ENV = "JOB_INTEL_GITHUB_TOKEN"
GITHUB_TOKEN_FILE = "github.token"
DEFAULT_DETAIL_COMMENT_LIMIT = 20
PLATFORM_ITEM_PATTERN = re.compile(
    r"^(?P<kind>issue|discussion|pull):(?P<repo>[^#]+)#(?P<number>\d+)$"
)
GITHUB_URL_PATTERN = re.compile(
    r"^https://github\.com/(?P<repo>[^/]+/[^/]+)/(?P<kind>issues|pull|discussions)/(?P<number>\d+)"
)


@dataclass(frozen=True)
class GitHubAuthConfig:
    token: str | None = None
    user_agent: str = "job-intel-local/0.1"

    @property
    def has_auth(self) -> bool:
        return self.token is not None and self.token.strip() != ""


@dataclass(frozen=True)
class ParsedGitHubRef:
    kind: str
    repo: str
    number: int


class GitHubConnectorError(RuntimeError):
    def __init__(self, error_code: ConnectorErrorCode, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message


class GitHubConnector:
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
        token: str | None = None,
        user_agent: str = "job-intel-local/0.1",
    ) -> None:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": user_agent,
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._owns_client = client is None
        self.client = client or httpx.Client(headers=headers, timeout=10.0)

    def close(self) -> None:
        if self._owns_client:
            self.client.close()

    def search(self, query: SearchQuery) -> list[DiscoveryResult]:
        try:
            response = self.client.get(
                REST_SEARCH_ISSUES_ENDPOINT,
                params={
                    "q": query.query_text,
                    "per_page": str(query.limit),
                    "sort": "updated",
                    "order": "desc",
                },
            )
        except httpx.TimeoutException as exc:
            raise GitHubConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise GitHubConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        payload = _json_response_or_error(response)
        return normalize_issue_search_payload(payload)

    def search_discussions(self, query_text: str, *, limit: int = 20) -> list[DiscoveryResult]:
        try:
            response = self.client.post(
                GRAPHQL_ENDPOINT,
                json=build_discussion_search_graphql_payload(query_text, limit=limit),
            )
        except httpx.TimeoutException as exc:
            raise GitHubConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise GitHubConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        payload = _json_response_or_error(response)
        errors = payload.get("errors")
        if isinstance(errors, list) and errors:
            raise GitHubConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                _graphql_error_message(errors),
            )
        return normalize_discussions_payload(payload)

    def fetch_detail(self, ref: SourceRef) -> FetchedSnapshot:
        parsed = _parse_source_ref(ref)
        if parsed is None:
            raise GitHubConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "GitHub source ref must include issue/discussion platform id or canonical URL",
            )
        if parsed.kind == "issue":
            issue = self._get_issue(parsed.repo, parsed.number)
            comments = self._get_issue_comments(
                parsed.repo,
                parsed.number,
                limit=DEFAULT_DETAIL_COMMENT_LIMIT,
            )
            return FetchedSnapshot(
                source_ref=ref,
                fetch_mode="api",
                status="success",
                raw_payload={"issue": issue, "comments": comments},
            )
        if parsed.kind == "discussion":
            discussion, comments = self._get_discussion(
                parsed.repo,
                parsed.number,
                limit=DEFAULT_DETAIL_COMMENT_LIMIT,
            )
            return FetchedSnapshot(
                source_ref=ref,
                fetch_mode="api",
                status="success",
                raw_payload={"discussion": discussion, "comments": comments},
            )
        return FetchedSnapshot(
            source_ref=ref,
            fetch_mode="unsupported",
            status="unsupported",
            error=f"GitHub detail fetch does not support {parsed.kind}",
        )

    def fetch_comments(self, ref: SourceRef, policy: CommentPolicy) -> CommentSnapshot:
        parsed = _parse_source_ref(ref)
        if parsed is None:
            raise GitHubConnectorError(
                ConnectorErrorCode.UNSUPPORTED,
                "GitHub source ref must include issue/discussion platform id or canonical URL",
            )
        if parsed.kind == "issue":
            return CommentSnapshot(
                source_ref=ref,
                comments=self._get_issue_comments(parsed.repo, parsed.number, limit=policy.top_n),
                partial=False,
            )
        if parsed.kind == "discussion":
            _, comments = self._get_discussion(parsed.repo, parsed.number, limit=policy.top_n)
            return CommentSnapshot(source_ref=ref, comments=comments, partial=False)
        return CommentSnapshot(source_ref=ref, comments=[], partial=True)

    def normalize(self, raw: Any) -> NormalizedSourceItem:
        if not isinstance(raw, dict):
            raise GitHubConnectorError(ConnectorErrorCode.SCHEMA_CHANGED, "raw item must be object")
        result = _normalize_issue(raw) or _normalize_discussion(raw)
        if result is None or result.raw_payload is None:
            raise GitHubConnectorError(ConnectorErrorCode.PARSE_EMPTY, "missing core fields")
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
                message="Live GitHub healthcheck requires external token configuration",
            )
        try:
            results = self.search(
                SearchQuery(
                    query_text=DEFAULT_HEALTHCHECK_QUERY,
                    source_id=SOURCE_ID,
                    limit=1,
                )
            )
        except GitHubConnectorError as exc:
            status = ConnectorStatus.UNAVAILABLE
            if exc.error_code in {
                ConnectorErrorCode.AUTH_REQUIRED,
                ConnectorErrorCode.RATE_LIMITED,
            }:
                status = ConnectorStatus.DEGRADED
            return ConnectorHealth(
                source_id=SOURCE_ID,
                status=status,
                checked_at=datetime.now().astimezone(),
                message=f"{exc.error_code}: {exc.message}",
            )
        return ConnectorHealth(
            source_id=SOURCE_ID,
            status=ConnectorStatus.OK,
            checked_at=datetime.now().astimezone(),
            message=f"GitHub search reachable; normalized {len(results)} result(s)",
        )

    def _get_issue(self, repo: str, number: int) -> dict[str, Any]:
        try:
            response = self.client.get(f"{REST_REPOS_ENDPOINT}/{repo}/issues/{number}")
        except httpx.TimeoutException as exc:
            raise GitHubConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise GitHubConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        payload = _json_response_or_error(response)
        if not isinstance(payload, dict):
            raise GitHubConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "GitHub issue detail payload is not JSON object",
            )
        return payload

    def _get_issue_comments(self, repo: str, number: int, *, limit: int) -> list[dict[str, Any]]:
        try:
            response = self.client.get(
                f"{REST_REPOS_ENDPOINT}/{repo}/issues/{number}/comments",
                params={"per_page": str(limit)},
            )
        except httpx.TimeoutException as exc:
            raise GitHubConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise GitHubConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        payload = _json_response_or_error(response, allow_array=True)
        if not isinstance(payload, list):
            raise GitHubConnectorError(
                ConnectorErrorCode.SCHEMA_CHANGED,
                "GitHub issue comments payload is not JSON array",
            )
        return [item for item in payload if isinstance(item, dict)]

    def _get_discussion(
        self,
        repo: str,
        number: int,
        *,
        limit: int,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        owner, name = repo.split("/", 1)
        try:
            response = self.client.post(
                GRAPHQL_ENDPOINT,
                json=build_discussion_detail_graphql_payload(
                    owner=owner,
                    name=name,
                    number=number,
                    comment_limit=limit,
                ),
            )
        except httpx.TimeoutException as exc:
            raise GitHubConnectorError(ConnectorErrorCode.NETWORK_TIMEOUT, str(exc)) from exc
        except httpx.HTTPError as exc:
            raise GitHubConnectorError(ConnectorErrorCode.SERVER_ERROR, str(exc)) from exc
        payload = _json_response_or_error(response)
        errors = payload.get("errors")
        if isinstance(errors, list) and errors:
            raise GitHubConnectorError(
                ConnectorErrorCode.SERVER_ERROR,
                _graphql_error_message(errors),
            )
        discussion = _discussion_detail(payload)
        comments = _discussion_comments(discussion)
        return discussion, comments


def build_discussion_search_graphql_payload(query_text: str, *, limit: int = 20) -> dict[str, Any]:
    return {
        "query": (
            "query($query: String!, $first: Int!) { "
            "search(query: $query, type: DISCUSSION, first: $first) { "
            "nodes { ... on Discussion { id number title url bodyText createdAt updatedAt "
            "author { login } repository { nameWithOwner } comments { totalCount } "
            "labels(first: 20) { nodes { name } } } } } }"
        ),
        "variables": {
            "query": query_text,
            "first": limit,
        },
    }


def build_discussion_detail_graphql_payload(
    *,
    owner: str,
    name: str,
    number: int,
    comment_limit: int = DEFAULT_DETAIL_COMMENT_LIMIT,
) -> dict[str, Any]:
    return {
        "query": (
            "query($owner: String!, $name: String!, $number: Int!, $first: Int!) { "
            "repository(owner: $owner, name: $name) { "
            "discussion(number: $number) { id number title url bodyText createdAt updatedAt "
            "author { login } repository { nameWithOwner } "
            "comments(first: $first) { totalCount nodes { author { login } "
            "authorAssociation bodyText createdAt updatedAt } } } } }"
        ),
        "variables": {
            "owner": owner,
            "name": name,
            "number": number,
            "first": comment_limit,
        },
    }


def load_github_auth_config(
    *,
    secrets_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> GitHubAuthConfig:
    raw_env = env or os.environ
    token = raw_env.get(GITHUB_TOKEN_ENV)
    if token and token.strip():
        return GitHubAuthConfig(token=token.strip())
    if secrets_dir is None:
        return GitHubAuthConfig()
    token_file = secrets_dir / GITHUB_TOKEN_FILE
    if token_file.exists():
        file_token = read_secret_text(token_file)
        return GitHubAuthConfig(token=file_token if file_token else None)
    return GitHubAuthConfig()


def build_github_connector_from_config(
    *,
    secrets_dir: Path | None = None,
    env: dict[str, str] | None = None,
) -> GitHubConnector:
    config = load_github_auth_config(secrets_dir=secrets_dir, env=env)
    return GitHubConnector(token=config.token, user_agent=config.user_agent)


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


def _json_response_or_error(response: httpx.Response, *, allow_array: bool = False) -> Any:
    if response.status_code in {401, 403}:
        raise GitHubConnectorError(
            ConnectorErrorCode.AUTH_REQUIRED,
            f"GitHub API returned HTTP {response.status_code}",
        )
    if response.status_code == 404:
        raise GitHubConnectorError(
            ConnectorErrorCode.NOT_FOUND,
            "GitHub API returned HTTP 404",
        )
    if response.status_code == 429:
        raise GitHubConnectorError(
            ConnectorErrorCode.RATE_LIMITED,
            "GitHub API returned HTTP 429",
        )
    if response.status_code >= 500:
        raise GitHubConnectorError(
            ConnectorErrorCode.SERVER_ERROR,
            f"GitHub API returned HTTP {response.status_code}",
        )
    payload = response.json()
    if allow_array and isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        raise GitHubConnectorError(
            ConnectorErrorCode.SCHEMA_CHANGED,
            "GitHub API payload is not JSON object",
        )
    message = payload.get("message")
    if isinstance(message, str) and "rate limit" in message.lower():
        raise GitHubConnectorError(ConnectorErrorCode.RATE_LIMITED, message)
    return payload


def _graphql_error_message(errors: list[Any]) -> str:
    first = errors[0]
    if isinstance(first, dict):
        message = first.get("message")
        if message:
            return str(message)
    return "GitHub GraphQL error"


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


def _discussion_detail(payload: dict[str, Any]) -> dict[str, Any]:
    data = payload.get("data")
    if not isinstance(data, dict):
        raise GitHubConnectorError(ConnectorErrorCode.SCHEMA_CHANGED, "missing GraphQL data")
    repository = data.get("repository")
    if not isinstance(repository, dict):
        raise GitHubConnectorError(ConnectorErrorCode.NOT_FOUND, "missing GitHub repository")
    discussion = repository.get("discussion")
    if not isinstance(discussion, dict):
        raise GitHubConnectorError(ConnectorErrorCode.NOT_FOUND, "missing GitHub discussion")
    return discussion


def _discussion_comments(discussion: dict[str, Any]) -> list[dict[str, Any]]:
    comments = discussion.get("comments")
    if not isinstance(comments, dict):
        return []
    nodes = comments.get("nodes")
    if not isinstance(nodes, list):
        return []
    return [item for item in nodes if isinstance(item, dict)]


def _parse_source_ref(ref: SourceRef) -> ParsedGitHubRef | None:
    platform_item_id = _string_or_none(ref.platform_item_id)
    if platform_item_id:
        parsed = _parse_platform_item_id(platform_item_id)
        if parsed is not None:
            return parsed
    return _parse_github_url(ref.canonical_url)


def _parse_platform_item_id(value: str) -> ParsedGitHubRef | None:
    match = PLATFORM_ITEM_PATTERN.match(value)
    if match is None:
        return None
    return ParsedGitHubRef(
        kind=match.group("kind"),
        repo=match.group("repo"),
        number=int(match.group("number")),
    )


def _parse_github_url(value: str) -> ParsedGitHubRef | None:
    match = GITHUB_URL_PATTERN.match(value)
    if match is None:
        return None
    kind_by_path = {
        "issues": "issue",
        "pull": "pull",
        "discussions": "discussion",
    }
    return ParsedGitHubRef(
        kind=kind_by_path[match.group("kind")],
        repo=match.group("repo"),
        number=int(match.group("number")),
    )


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
