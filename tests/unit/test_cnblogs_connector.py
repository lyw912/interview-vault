import json
from pathlib import Path

import httpx
import pytest
import respx

from job_intel.connectors.base import SearchQuery, SourceRef
from job_intel.connectors.cnblogs import (
    CNBLOGS_POST_ENDPOINT,
    CNBLOGS_SEARCH_ENDPOINT,
    CnblogsConnector,
    CnblogsConnectorError,
    build_cnblogs_search_url,
    normalize_search_payload,
)
from job_intel.db.models import ConnectorErrorCode

SEARCH_FIXTURE = Path("tests/fixtures/json/cnblogs/search_sample.json")
EXPECTED_FIXTURE = Path("tests/fixtures/json/cnblogs/search_expected.json")
DETAIL_FIXTURE = Path("tests/fixtures/json/cnblogs/detail_sample.json")


def test_build_cnblogs_search_url_contains_query_page_and_limit() -> None:
    url = build_cnblogs_search_url("Go pprof", limit=5, page=2)

    assert url.startswith(CNBLOGS_SEARCH_ENDPOINT)
    assert "keyWords=Go+pprof" in url
    assert "pageIndex=2" in url
    assert "pageSize=5" in url


def test_cnblogs_connector_adds_bearer_token_header() -> None:
    connector = CnblogsConnector(client=None, access_token="secret-token")

    assert connector.client.headers["Authorization"] == "Bearer secret-token"
    connector.close()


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
            "blog_name": result.raw_payload["blog_name"] if result.raw_payload else None,
            "blog_app": result.raw_payload["blog_app"] if result.raw_payload else None,
            "view_count": result.raw_payload["view_count"] if result.raw_payload else None,
            "comment_count": result.raw_payload["comment_count"] if result.raw_payload else None,
            "digg_count": result.raw_payload["digg_count"] if result.raw_payload else None,
            "tags": result.raw_payload["tags"] if result.raw_payload else None,
            "categories": result.raw_payload["categories"] if result.raw_payload else None,
        }
        for result in results
    ]

    assert simplified == expected
    assert len(results) == 2
    assert "goroutine 泄漏" in results[0].snippet
    assert "<strong>" not in results[0].snippet
    assert results[0].published_at is not None


def test_normalize_search_payload_accepts_array_payload() -> None:
    payload = json.loads(SEARCH_FIXTURE.read_text(encoding="utf-8"))

    results = normalize_search_payload(payload["results"])

    assert len(results) == 2
    assert results[1].title == "RAG 评测集回放：从召回漂移到工具调用超时"


@respx.mock
def test_cnblogs_connector_search_normalizes_response() -> None:
    payload = json.loads(SEARCH_FIXTURE.read_text(encoding="utf-8"))
    respx.get(CNBLOGS_SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = CnblogsConnector(client=httpx.Client())

    results = connector.search(SearchQuery(source_id="cnblogs", query_text="Go pprof", limit=2))

    assert len(results) == 2
    assert results[0].title == "Go 服务 pprof 定位 goroutine 泄漏的一次线上排查"


@respx.mock
def test_cnblogs_connector_fetch_detail_requires_platform_id() -> None:
    connector = CnblogsConnector(client=httpx.Client())

    with pytest.raises(CnblogsConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(
                source_id="cnblogs",
                canonical_url="https://www.cnblogs.com/backend-lab/p/post.html",
            )
        )

    assert exc_info.value.error_code == ConnectorErrorCode.UNSUPPORTED


@respx.mock
def test_cnblogs_connector_fetch_detail_returns_json_snapshot() -> None:
    payload = json.loads(DETAIL_FIXTURE.read_text(encoding="utf-8"))
    respx.get(f"{CNBLOGS_POST_ENDPOINT}/12990001").mock(
        return_value=httpx.Response(200, json=payload)
    )
    connector = CnblogsConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="cnblogs",
            canonical_url="https://www.cnblogs.com/backend-lab/p/go-pprof-goroutine-leak.html",
            platform_item_id="cnblogs:12990001",
        )
    )

    assert snapshot.fetch_mode == "api"
    assert snapshot.status == "success"
    assert isinstance(snapshot.raw_payload, dict)
    assert snapshot.raw_payload["Id"] == 12990001


@respx.mock
def test_cnblogs_connector_maps_401_to_auth_required() -> None:
    respx.get(CNBLOGS_SEARCH_ENDPOINT).mock(return_value=httpx.Response(401))
    connector = CnblogsConnector(client=httpx.Client())

    with pytest.raises(CnblogsConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="cnblogs", query_text="auth"))

    assert exc_info.value.error_code == ConnectorErrorCode.AUTH_REQUIRED


@respx.mock
def test_cnblogs_connector_maps_429_to_rate_limited() -> None:
    respx.get(CNBLOGS_SEARCH_ENDPOINT).mock(return_value=httpx.Response(429))
    connector = CnblogsConnector(client=httpx.Client())

    with pytest.raises(CnblogsConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="cnblogs", query_text="rate limited"))

    assert exc_info.value.error_code == ConnectorErrorCode.RATE_LIMITED


@respx.mock
def test_cnblogs_connector_maps_server_error() -> None:
    respx.get(CNBLOGS_SEARCH_ENDPOINT).mock(return_value=httpx.Response(503))
    connector = CnblogsConnector(client=httpx.Client())

    with pytest.raises(CnblogsConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="cnblogs", query_text="server error"))

    assert exc_info.value.error_code == ConnectorErrorCode.SERVER_ERROR


@respx.mock
def test_cnblogs_connector_rejects_non_json_response() -> None:
    respx.get(CNBLOGS_SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, text="<html></html>"))
    connector = CnblogsConnector(client=httpx.Client())

    with pytest.raises(CnblogsConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="cnblogs", query_text="schema drift"))

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


def test_normalize_search_payload_rejects_non_object_or_array() -> None:
    with pytest.raises(CnblogsConnectorError) as exc_info:
        normalize_search_payload("not-json-object")

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED
