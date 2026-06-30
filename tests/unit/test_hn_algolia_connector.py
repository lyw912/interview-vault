import json
from pathlib import Path

import httpx
import pytest
import respx

from job_intel.connectors.base import CommentPolicy, SearchQuery, SourceRef
from job_intel.connectors.hn_algolia import (
    HN_ITEM_ENDPOINT,
    HN_SEARCH_BY_DATE_ENDPOINT,
    HN_SEARCH_ENDPOINT,
    HnAlgoliaConnector,
    HnAlgoliaConnectorError,
    build_hn_search_url,
    flatten_item_comments,
    normalize_search_payload,
)
from job_intel.db.models import ConnectorErrorCode

SEARCH_FIXTURE = Path("tests/fixtures/json/hn_algolia/search_sample.json")
EXPECTED_FIXTURE = Path("tests/fixtures/json/hn_algolia/search_expected.json")
DETAIL_FIXTURE = Path("tests/fixtures/json/hn_algolia/item_detail_sample.json")


def test_build_hn_search_url_contains_query_tags_page_and_limit() -> None:
    url = build_hn_search_url("agent evaluation", limit=5, page=2, tags="story")

    assert url.startswith(HN_SEARCH_ENDPOINT)
    assert "query=agent+evaluation" in url
    assert "tags=story" in url
    assert "hitsPerPage=5" in url
    assert "page=2" in url


def test_build_hn_search_url_supports_date_sorted_endpoint() -> None:
    url = build_hn_search_url("rag eval", search_by_date=True)

    assert url.startswith(HN_SEARCH_BY_DATE_ENDPOINT)


def test_normalize_search_payload_matches_expected_fixture() -> None:
    payload = json.loads(SEARCH_FIXTURE.read_text(encoding="utf-8"))
    expected = json.loads(EXPECTED_FIXTURE.read_text(encoding="utf-8"))

    results = normalize_search_payload(payload)
    simplified = [
        {
            "source_id": result.source_id,
            "title": result.title,
            "canonical_url": result.canonical_url,
            "author": result.author,
            "platform_item_id": result.raw_payload["platform_item_id"]
            if result.raw_payload
            else None,
            "item_type": result.raw_payload["item_type"] if result.raw_payload else None,
            "hn_url": result.raw_payload["hn_url"] if result.raw_payload else None,
            "external_url": result.raw_payload["external_url"] if result.raw_payload else None,
            "points": result.raw_payload["points"] if result.raw_payload else None,
            "num_comments": result.raw_payload["num_comments"] if result.raw_payload else None,
            "tags": result.raw_payload["tags"] if result.raw_payload else None,
            "child_ids": result.raw_payload["child_ids"] if result.raw_payload else None,
        }
        for result in results
    ]

    assert simplified == expected
    assert len(results) == 2
    assert "retrieval drift" in results[1].snippet
    assert results[0].published_at is not None
    assert results[0].raw_payload is not None
    assert results[0].raw_payload["comment_count"] == results[0].raw_payload["num_comments"]
    assert results[0].raw_payload["vote_count"] == results[0].raw_payload["points"]


@respx.mock
def test_hn_algolia_connector_search_normalizes_response() -> None:
    payload = json.loads(SEARCH_FIXTURE.read_text(encoding="utf-8"))
    respx.get(HN_SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = HnAlgoliaConnector(client=httpx.Client())

    results = connector.search(
        SearchQuery(source_id="hn_algolia", query_text="agent evaluation", limit=2)
    )

    assert len(results) == 2
    assert results[0].title == "Strengthening AI Agent Hijacking Evaluations"


@respx.mock
def test_hn_algolia_connector_fetch_detail_requires_platform_id() -> None:
    connector = HnAlgoliaConnector(client=httpx.Client())

    with pytest.raises(HnAlgoliaConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(
                source_id="hn_algolia",
                canonical_url="https://news.ycombinator.com/item?id=42000001",
            )
        )

    assert exc_info.value.error_code == ConnectorErrorCode.UNSUPPORTED


@respx.mock
def test_hn_algolia_connector_fetch_detail_returns_json_snapshot() -> None:
    payload = json.loads(DETAIL_FIXTURE.read_text(encoding="utf-8"))
    respx.get(f"{HN_ITEM_ENDPOINT}/42000001").mock(
        return_value=httpx.Response(200, json=payload)
    )
    connector = HnAlgoliaConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="hn_algolia",
            canonical_url="https://news.ycombinator.com/item?id=42000001",
            platform_item_id="hn_algolia:42000001",
        )
    )

    assert snapshot.fetch_mode == "api"
    assert snapshot.status == "success"
    assert isinstance(snapshot.raw_payload, dict)
    assert snapshot.raw_payload["id"] == 42000001


def test_flatten_item_comments_cleans_html_and_limits_results() -> None:
    payload = json.loads(DETAIL_FIXTURE.read_text(encoding="utf-8"))

    comments = flatten_item_comments(payload, limit=2)

    assert comments == [
        {
            "id": 42000002,
            "author": "search_ops",
            "text": (
                "Retrieval drift shows up after embedding model upgrades unless you replay "
                "golden queries."
            ),
            "created_at": "2025-01-05T10:00:00Z",
            "points": 31,
            "parent_id": 42000001,
            "depth": 0,
        },
        {
            "id": 42000003,
            "author": "eval_builder",
            "text": "The workaround is versioned corpora plus regression evals.",
            "created_at": "2025-01-05T10:10:00Z",
            "points": 12,
            "parent_id": 42000002,
            "depth": 1,
        },
    ]


@respx.mock
def test_hn_algolia_connector_fetch_comments_uses_item_detail() -> None:
    payload = json.loads(DETAIL_FIXTURE.read_text(encoding="utf-8"))
    respx.get(f"{HN_ITEM_ENDPOINT}/42000001").mock(
        return_value=httpx.Response(200, json=payload)
    )
    connector = HnAlgoliaConnector(client=httpx.Client())

    comments = connector.fetch_comments(
        SourceRef(
            source_id="hn_algolia",
            canonical_url="https://news.ycombinator.com/item?id=42000001",
            platform_item_id="hn_algolia:42000001",
        ),
        CommentPolicy(top_n=3),
    )

    assert len(comments.comments) == 3
    assert comments.partial is True
    assert comments.comments[2]["author"] == "agent_sre"


@respx.mock
def test_hn_algolia_connector_maps_429_to_rate_limited() -> None:
    respx.get(HN_SEARCH_ENDPOINT).mock(return_value=httpx.Response(429))
    connector = HnAlgoliaConnector(client=httpx.Client())

    with pytest.raises(HnAlgoliaConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="hn_algolia", query_text="rate limited"))

    assert exc_info.value.error_code == ConnectorErrorCode.RATE_LIMITED


@respx.mock
def test_hn_algolia_connector_maps_server_error() -> None:
    respx.get(HN_SEARCH_ENDPOINT).mock(return_value=httpx.Response(503))
    connector = HnAlgoliaConnector(client=httpx.Client())

    with pytest.raises(HnAlgoliaConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="hn_algolia", query_text="server error"))

    assert exc_info.value.error_code == ConnectorErrorCode.SERVER_ERROR


@respx.mock
def test_hn_algolia_connector_rejects_non_json_response() -> None:
    respx.get(HN_SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, text="<html></html>"))
    connector = HnAlgoliaConnector(client=httpx.Client())

    with pytest.raises(HnAlgoliaConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="hn_algolia", query_text="schema drift"))

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


def test_normalize_search_payload_rejects_non_object() -> None:
    with pytest.raises(HnAlgoliaConnectorError) as exc_info:
        normalize_search_payload([])

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED
