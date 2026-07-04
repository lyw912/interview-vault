import json
from pathlib import Path

from job_intel.connectors.leetcode_discuss import normalize_discuss_topics_payload

FIXTURE_DIR = Path("tests/fixtures/json/leetcode")


def test_leetcode_discuss_fixture_replay_matches_expected_output() -> None:
    payload = json.loads((FIXTURE_DIR / "discuss_topics_sample.json").read_text("utf-8"))
    expected = json.loads((FIXTURE_DIR / "discuss_topics_expected.json").read_text("utf-8"))

    results = normalize_discuss_topics_payload(payload)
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
    assert results[0].raw_payload["tags"] == ["TikTok", "Backend", "System Design"]
    assert results[0].raw_payload["comment_count"] == 12


def test_leetcode_discuss_post_items_fixture_replay_matches_expected_output() -> None:
    payload = json.loads((FIXTURE_DIR / "discuss_post_items_sample.json").read_text("utf-8"))
    expected = json.loads((FIXTURE_DIR / "discuss_post_items_expected.json").read_text("utf-8"))

    results = normalize_discuss_topics_payload(payload)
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
    assert results[0].raw_payload["tags"] == ["求职面试", "Backend"]
    assert results[0].raw_payload["comment_count"] == 2
    assert results[0].raw_payload["view_count"] == 242


def test_leetcode_discuss_fixture_replay_skips_malformed_payload() -> None:
    payload = {
        "data": {
            "articles": [
                {"id": 1, "title": "missing snippet", "slug": "missing-snippet"},
                {"summary": "missing id", "title": "No id"},
                "not an object",
            ]
        }
    }

    assert normalize_discuss_topics_payload(payload) == []
