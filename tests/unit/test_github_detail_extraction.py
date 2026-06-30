import json
from pathlib import Path

from job_intel.extraction.github_detail import (
    extract_github_discussion_detail,
    extract_github_issue_detail,
)

FIXTURE_DIR = Path("tests/fixtures/json/github")


def test_extract_github_issue_detail_finds_maintainer_workaround_and_pr() -> None:
    payload = json.loads((FIXTURE_DIR / "issue_detail_sample.json").read_text("utf-8"))

    detail = extract_github_issue_detail(payload)

    assert detail.title == "Tool calling retries lose trace context"
    assert detail.repository == "langchain-ai/langgraph"
    assert detail.item_type == "issue"
    assert detail.author == "framework-user"
    assert "production debugging" in detail.clean_text
    assert detail.maintainer_comments == [
        "Confirmed limitation. Workaround: pass the trace id explicitly in the retry config. "
        "Fix is linked in PR #456 and will ship in v0.2.1."
    ]
    assert detail.workarounds == ["pass the trace id explicitly in the retry config"]
    assert detail.linked_prs == ["#456"]
    assert detail.evidence_types == [
        "framework_pain_point",
        "bug_reproduction",
        "production_symptom",
        "maintainer_comment",
        "workaround",
        "pr_link",
        "release_note",
    ]


def test_extract_github_discussion_detail_finds_metrics_and_maintainer_comment() -> None:
    payload = json.loads((FIXTURE_DIR / "discussion_detail_sample.json").read_text("utf-8"))

    detail = extract_github_discussion_detail(payload)

    assert detail.title == "Evaluating agent tool-use reliability in production"
    assert detail.repository == "openai/openai-cookbook"
    assert detail.item_type == "discussion"
    assert detail.author == "agent-builder"
    assert detail.maintainer_comments == [
        "Track failed tool calls, fallback success rate, latency, and unsafe action blocks. "
        "Link these metrics to traces and release dashboards."
    ]
    assert "production_symptom" in detail.evidence_types
    assert "maintainer_comment" in detail.evidence_types


def test_extract_github_issue_detail_raises_for_empty_body() -> None:
    try:
        extract_github_issue_detail({"issue": {"title": "empty", "body": ""}, "comments": []})
    except ValueError as exc:
        assert "requires body" in str(exc)
    else:
        raise AssertionError("expected ValueError")
