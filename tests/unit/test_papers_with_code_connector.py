import json
from pathlib import Path

import httpx
import pytest
import respx

from job_intel.connectors.base import SearchQuery, SourceRef
from job_intel.connectors.papers_with_code import (
    PAPERS_ENDPOINT,
    PapersWithCodeConnector,
    PapersWithCodeConnectorError,
    build_papers_search_url,
    normalize_papers_payload,
)
from job_intel.db.models import ConnectorErrorCode

SAMPLE_FIXTURE = Path("tests/fixtures/json/papers_with_code/papers_sample.json")
EXPECTED_FIXTURE = Path("tests/fixtures/json/papers_with_code/papers_expected.json")


def test_build_papers_search_url_contains_query_page_and_limit() -> None:
    url = build_papers_search_url("agent evaluation", limit=5, page=2)

    assert url.startswith(PAPERS_ENDPOINT)
    assert "q=agent+evaluation" in url
    assert "items_per_page=5" in url
    assert "page=2" in url


def test_normalize_papers_payload_matches_expected_fixture() -> None:
    payload = json.loads(SAMPLE_FIXTURE.read_text(encoding="utf-8"))
    expected = json.loads(EXPECTED_FIXTURE.read_text(encoding="utf-8"))

    results = normalize_papers_payload(payload)
    simplified = [
        {
            "source_id": result.source_id,
            "title": result.title,
            "canonical_url": result.canonical_url,
            "author": result.author,
            "platform_item_id": result.raw_payload["platform_item_id"]
            if result.raw_payload
            else None,
            "arxiv_id": result.raw_payload["arxiv_id"] if result.raw_payload else None,
            "paper_url": result.raw_payload["paper_url"] if result.raw_payload else None,
            "repository_urls": result.raw_payload["repository_urls"]
            if result.raw_payload
            else None,
            "tasks": [item["name"] for item in result.raw_payload["tasks"]]
            if result.raw_payload
            else None,
            "methods": [item["name"] for item in result.raw_payload["methods"]]
            if result.raw_payload
            else None,
            "datasets": [item["name"] for item in result.raw_payload["datasets"]]
            if result.raw_payload
            else None,
            "results": [item["name"] for item in result.raw_payload["results"]]
            if result.raw_payload
            else None,
        }
        for result in results
    ]

    assert simplified == expected
    assert "tool-calling agents" in results[0].snippet
    assert results[0].published_at is not None


@respx.mock
def test_papers_with_code_connector_search_normalizes_response() -> None:
    payload = json.loads(SAMPLE_FIXTURE.read_text(encoding="utf-8"))
    respx.get(PAPERS_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = PapersWithCodeConnector(client=httpx.Client())

    results = connector.search(
        SearchQuery(source_id="papers_with_code", query_text="agent evaluation", limit=2)
    )

    assert len(results) == 2
    assert results[0].title == "Benchmarking Tool-Using Agents with Repository Feedback"


@respx.mock
def test_papers_with_code_connector_fetch_detail_requires_platform_id() -> None:
    connector = PapersWithCodeConnector(client=httpx.Client())

    with pytest.raises(PapersWithCodeConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(
                source_id="papers_with_code",
                canonical_url="https://paperswithcode.com/paper/example",
            )
        )

    assert exc_info.value.error_code == ConnectorErrorCode.UNSUPPORTED


@respx.mock
def test_papers_with_code_connector_fetch_detail_returns_json_snapshot() -> None:
    payload = json.loads(SAMPLE_FIXTURE.read_text(encoding="utf-8"))
    paper = payload["results"][0]
    respx.get(f"{PAPERS_ENDPOINT}pwc-001/").mock(return_value=httpx.Response(200, json=paper))
    connector = PapersWithCodeConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="papers_with_code",
            canonical_url="https://paperswithcode.com/paper/benchmarking-tool-using-agents-with",
            platform_item_id="papers_with_code:pwc-001",
        )
    )

    assert snapshot.fetch_mode == "api"
    assert snapshot.status == "success"
    assert isinstance(snapshot.raw_payload, dict)
    assert snapshot.raw_payload["id"] == "pwc-001"


@respx.mock
def test_papers_with_code_connector_maps_429_to_rate_limited() -> None:
    respx.get(PAPERS_ENDPOINT).mock(return_value=httpx.Response(429))
    connector = PapersWithCodeConnector(client=httpx.Client())

    with pytest.raises(PapersWithCodeConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="papers_with_code", query_text="rate limited"))

    assert exc_info.value.error_code == ConnectorErrorCode.RATE_LIMITED


@respx.mock
def test_papers_with_code_connector_maps_server_error() -> None:
    respx.get(PAPERS_ENDPOINT).mock(return_value=httpx.Response(503))
    connector = PapersWithCodeConnector(client=httpx.Client())

    with pytest.raises(PapersWithCodeConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="papers_with_code", query_text="server error"))

    assert exc_info.value.error_code == ConnectorErrorCode.SERVER_ERROR


@respx.mock
def test_papers_with_code_connector_maps_redirect_to_unsupported() -> None:
    respx.get(PAPERS_ENDPOINT).mock(
        return_value=httpx.Response(
            302,
            headers={"location": "https://huggingface.co/papers/trending"},
        )
    )
    connector = PapersWithCodeConnector(client=httpx.Client())

    with pytest.raises(PapersWithCodeConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="papers_with_code", query_text="redirected"))

    assert exc_info.value.error_code == ConnectorErrorCode.UNSUPPORTED


@respx.mock
def test_papers_with_code_connector_rejects_non_json_response() -> None:
    respx.get(PAPERS_ENDPOINT).mock(return_value=httpx.Response(200, text="<html></html>"))
    connector = PapersWithCodeConnector(client=httpx.Client())

    with pytest.raises(PapersWithCodeConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="papers_with_code", query_text="schema drift"))

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


def test_normalize_papers_payload_rejects_non_object() -> None:
    with pytest.raises(PapersWithCodeConnectorError) as exc_info:
        normalize_papers_payload([])

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED
