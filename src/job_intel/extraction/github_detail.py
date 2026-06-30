import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GitHubDetailExtraction:
    item_type: str
    title: str
    canonical_url: str | None
    repository: str | None
    number: int | None
    author: str | None
    clean_text: str
    maintainer_comments: list[str]
    workarounds: list[str]
    linked_prs: list[str]
    evidence_types: list[str]


MAINTAINER_ASSOCIATIONS = {"MEMBER", "OWNER", "COLLABORATOR"}
WORKAROUND_PATTERN = re.compile(r"workaround:\s*([^\.]+)", re.IGNORECASE)
PR_PATTERN = re.compile(r"PR\s*(#\d+)", re.IGNORECASE)
RELEASE_PATTERN = re.compile(r"\bv\d+\.\d+(?:\.\d+)?\b", re.IGNORECASE)


def extract_github_issue_detail(payload: dict[str, Any]) -> GitHubDetailExtraction:
    issue = payload.get("issue")
    if not isinstance(issue, dict):
        msg = "GitHub issue detail requires issue object"
        raise ValueError(msg)
    body = _string_or_none(issue.get("body"))
    if body is None:
        msg = "GitHub issue detail extraction requires body"
        raise ValueError(msg)
    comments = payload.get("comments")
    return _build_detail(
        item_type="issue",
        title=_string_or_none(issue.get("title")) or "Untitled GitHub issue",
        canonical_url=_string_or_none(issue.get("html_url") or issue.get("url")),
        repository=_repo_from_issue(issue),
        number=_int_or_none(issue.get("number")),
        author=_author_login(issue.get("user")),
        clean_text=body,
        comments=comments if isinstance(comments, list) else [],
    )


def extract_github_discussion_detail(payload: dict[str, Any]) -> GitHubDetailExtraction:
    discussion = payload.get("discussion")
    if not isinstance(discussion, dict):
        msg = "GitHub discussion detail requires discussion object"
        raise ValueError(msg)
    body = _string_or_none(discussion.get("bodyText") or discussion.get("body"))
    if body is None:
        msg = "GitHub discussion detail extraction requires body"
        raise ValueError(msg)
    comments = payload.get("comments")
    return _build_detail(
        item_type="discussion",
        title=_string_or_none(discussion.get("title")) or "Untitled GitHub discussion",
        canonical_url=_string_or_none(discussion.get("url")),
        repository=_repo_from_discussion(discussion),
        number=_int_or_none(discussion.get("number")),
        author=_author_login(discussion.get("author")),
        clean_text=body,
        comments=comments if isinstance(comments, list) else [],
    )


def _build_detail(
    *,
    item_type: str,
    title: str,
    canonical_url: str | None,
    repository: str | None,
    number: int | None,
    author: str | None,
    clean_text: str,
    comments: list[Any],
) -> GitHubDetailExtraction:
    maintainer_comments = _maintainer_comments(comments)
    combined_text = " ".join([clean_text, *maintainer_comments])
    workarounds = WORKAROUND_PATTERN.findall(combined_text)
    linked_prs = PR_PATTERN.findall(combined_text)
    evidence_types = _evidence_types(combined_text, maintainer_comments, workarounds, linked_prs)
    return GitHubDetailExtraction(
        item_type=item_type,
        title=title,
        canonical_url=canonical_url,
        repository=repository,
        number=number,
        author=author,
        clean_text=clean_text,
        maintainer_comments=maintainer_comments,
        workarounds=[item.strip() for item in workarounds],
        linked_prs=linked_prs,
        evidence_types=evidence_types,
    )


def _maintainer_comments(comments: list[Any]) -> list[str]:
    selected: list[str] = []
    for comment in comments:
        if not isinstance(comment, dict):
            continue
        association = _string_or_none(
            comment.get("author_association") or comment.get("authorAssociation")
        )
        body = _string_or_none(comment.get("body") or comment.get("bodyText"))
        if body and association in MAINTAINER_ASSOCIATIONS and not _is_bot_comment(comment, body):
            selected.append(body)
    return selected


def _evidence_types(
    combined_text: str,
    maintainer_comments: list[str],
    workarounds: list[str],
    linked_prs: list[str],
) -> list[str]:
    lowered = combined_text.lower()
    evidence = ["framework_pain_point"]
    if any(keyword in lowered for keyword in ("reproduction", "reproduce", "failed tool call")):
        evidence.append("bug_reproduction")
    if any(
        keyword in lowered
        for keyword in ("production", "latency", "trace", "metrics", "dashboard", "debugging")
    ):
        evidence.append("production_symptom")
    if maintainer_comments:
        evidence.append("maintainer_comment")
    if workarounds:
        evidence.append("workaround")
    if linked_prs:
        evidence.append("pr_link")
    if RELEASE_PATTERN.search(combined_text):
        evidence.append("release_note")
    return evidence


def _repo_from_issue(issue: dict[str, Any]) -> str | None:
    repository = issue.get("repository")
    if isinstance(repository, dict):
        return _string_or_none(repository.get("full_name"))
    repo_url = _string_or_none(issue.get("repository_url"))
    if repo_url and "/repos/" in repo_url:
        return repo_url.rsplit("/repos/", 1)[1]
    return None


def _repo_from_discussion(discussion: dict[str, Any]) -> str | None:
    repository = discussion.get("repository")
    if isinstance(repository, dict):
        return _string_or_none(repository.get("nameWithOwner") or repository.get("full_name"))
    return None


def _author_login(author: object) -> str | None:
    if not isinstance(author, dict):
        return None
    return _string_or_none(author.get("login"))


def _is_bot_comment(comment: dict[str, Any], body: str) -> bool:
    user = comment.get("user") or comment.get("author")
    login = _author_login(user)
    return (login is not None and login.endswith("[bot]")) or "marked stale" in body.lower()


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
