import json
from pathlib import Path

from job_intel.connectors.zhihu import normalize_search_v3_payload

FIXTURE_DIR = Path("tests/fixtures/json/zhihu")


def test_zhihu_search_v3_fixture_replay_matches_expected_output() -> None:
    payload = json.loads((FIXTURE_DIR / "search_v3_sample.json").read_text(encoding="utf-8"))
    expected = json.loads((FIXTURE_DIR / "search_v3_expected.json").read_text(encoding="utf-8"))

    results = normalize_search_v3_payload(payload)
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
    assert results[0].raw_payload is not None
    assert results[0].raw_payload["comment_count"] == 12
    assert results[0].raw_payload["vote_count"] == 88
    assert results[0].raw_payload["favorite_count"] == 21


def test_zhihu_search_v3_fixture_skips_unknown_result_types() -> None:
    payload = {
        "data": [
            {"object": {"type": "topic", "id": 1, "name": "topic"}},
            {"object": {"type": "answer", "id": 2, "url": "https://z/a/2", "question": {}}},
        ]
    }

    assert normalize_search_v3_payload(payload) == []
