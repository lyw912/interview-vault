import json
from pathlib import Path

from job_intel.connectors.nowcoder import normalize_discuss_search_payload

FIXTURE_DIR = Path("tests/fixtures/json/nowcoder")


def test_nowcoder_discuss_fixture_replay_matches_expected_output() -> None:
    payload = json.loads((FIXTURE_DIR / "discuss_search_sample.json").read_text(encoding="utf-8"))
    expected = json.loads(
        (FIXTURE_DIR / "discuss_search_expected.json").read_text(encoding="utf-8")
    )

    results = normalize_discuss_search_payload(payload)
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
    assert results[0].raw_payload["company"] == "字节跳动"
    assert results[0].raw_payload["role"] == "后端开发"
    assert results[0].raw_payload["stage"] == "一面/二面"
    assert results[0].raw_payload["comment_count"] == 18


def test_nowcoder_pc_search_fixture_replay_matches_expected_output() -> None:
    payload = json.loads((FIXTURE_DIR / "pc_search_sample.json").read_text(encoding="utf-8"))
    expected = json.loads((FIXTURE_DIR / "pc_search_expected.json").read_text(encoding="utf-8"))

    results = normalize_discuss_search_payload(payload)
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
    assert results[0].raw_payload["item_type"] == "feed"
    assert results[0].raw_payload["comment_count"] == 9
    assert results[0].raw_payload["view_count"] == 574
    assert results[1].raw_payload is not None
    assert results[1].raw_payload["item_type"] == "discuss"


def test_nowcoder_discuss_fixture_replay_skips_malformed_payload() -> None:
    payload = {
        "data": {
            "records": [
                {"id": 1, "title": "missing snippet", "url": "https://www.nowcoder.com/discuss/1"},
                {"summary": "missing id", "title": "No id"},
                "not an object",
            ]
        }
    }

    assert normalize_discuss_search_payload(payload) == []
