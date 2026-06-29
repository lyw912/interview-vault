import json
from pathlib import Path

from job_intel.connectors.github import (
    normalize_discussions_payload,
    normalize_issue_search_payload,
)

FIXTURE_DIR = Path("tests/fixtures/json/github")


def test_github_issue_and_discussion_fixtures_match_expected_output() -> None:
    issue_payload = json.loads((FIXTURE_DIR / "search_issues_sample.json").read_text("utf-8"))
    discussion_payload = json.loads((FIXTURE_DIR / "discussions_sample.json").read_text("utf-8"))
    expected = json.loads((FIXTURE_DIR / "search_expected.json").read_text("utf-8"))

    results = [
        *normalize_issue_search_payload(issue_payload),
        *normalize_discussions_payload(discussion_payload),
    ]
    simplified = [
        {
            "source_id": result.source_id,
            "title": result.title,
            "canonical_url": result.canonical_url,
            "snippet": result.snippet,
            "author": result.author,
            "platform_item_id": result.raw_payload["platform_item_id"]
            if result.raw_payload
            else None,
        }
        for result in results
    ]

    assert simplified == expected
    assert results[0].published_at is not None
    assert results[0].raw_payload is not None
    assert results[0].raw_payload["repository"] == "langchain-ai/langgraph"
    assert results[0].raw_payload["labels"] == ["bug", "tool-calling"]
    assert results[2].raw_payload is not None
    assert results[2].raw_payload["item_type"] == "discussion"


def test_github_fixture_replay_skips_malformed_payload() -> None:
    issue_payload = {
        "items": [
            {"title": "missing repo", "body": "useful", "number": 1},
            {"repository_url": "https://api.github.com/repos/a/b", "body": "missing title"},
            "not an object",
        ]
    }
    discussion_payload = {"data": {"search": {"nodes": [{"title": "missing body"}]}}}

    assert normalize_issue_search_payload(issue_payload) == []
    assert normalize_discussions_payload(discussion_payload) == []
