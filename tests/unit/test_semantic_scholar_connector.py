import json
from pathlib import Path

import httpx
import pytest
import respx

from job_intel.connectors.base import SearchQuery
from job_intel.connectors.semantic_scholar import (
    GRAPH_PAPER_SEARCH_ENDPOINT,
    SemanticScholarConnector,
    SemanticScholarConnectorError,
    build_paper_search_url,
    normalize_paper_search_payload,
)
from job_intel.db.models import ConnectorErrorCode

SAMPLE_FIXTURE = Path("tests/fixtures/json/semantic_scholar/search_sample.json")
EXPECTED_FIXTURE = Path("tests/fixtures/json/semantic_scholar/search_expected.json")


def test_build_paper_search_url_contains_query_fields_and_limit() -> None:
    url = build_paper_search_url("agent evaluation", limit=5, offset=10)

    assert url.startswith(GRAPH_PAPER_SEARCH_ENDPOINT)
    assert "query=agent+evaluation" in url
    assert "limit=5" in url
    assert "offset=10" in url
    assert "fields=" in url


def test_normalize_paper_search_payload_matches_expected_fixture() -> None:
    payload = json.loads(SAMPLE_FIXTURE.read_text(encoding="utf-8"))
    expected = json.loads(EXPECTED_FIXTURE.read_text(encoding="utf-8"))

    results = normalize_paper_search_payload(payload)
    simplified = [
        {
            "source_id": result.source_id,
            "title": result.title,
            "canonical_url": result.canonical_url,
            "author": result.author,
            "platform_item_id": result.raw_payload["platform_item_id"]
            if result.raw_payload
            else None,
            "arxiv_id": result.raw_payload["external_ids"].get("ArXiv")
            if result.raw_payload
            else None,
            "doi": result.raw_payload["external_ids"].get("DOI") if result.raw_payload else None,
            "citation_count": result.raw_payload["citation_count"] if result.raw_payload else None,
            "open_access_pdf_url": result.raw_payload["open_access_pdf_url"]
            if result.raw_payload
            else None,
        }
        for result in results
    ]

    assert simplified == expected
    assert "tool-calling agents" in results[0].snippet
    assert results[0].published_at is not None


@respx.mock
def test_semantic_scholar_connector_search_normalizes_response() -> None:
    payload = json.loads(SAMPLE_FIXTURE.read_text(encoding="utf-8"))
    respx.get(GRAPH_PAPER_SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = SemanticScholarConnector(client=httpx.Client())

    results = connector.search(
        SearchQuery(source_id="semantic_scholar", query_text="agent evaluation", limit=2)
    )

    assert len(results) == 2
    assert results[0].title == "Benchmarking Tool-Using Agents for Retrieval Augmented Generation"


@respx.mock
def test_semantic_scholar_connector_maps_429_to_rate_limited() -> None:
    respx.get(GRAPH_PAPER_SEARCH_ENDPOINT).mock(return_value=httpx.Response(429))
    connector = SemanticScholarConnector(client=httpx.Client())

    with pytest.raises(SemanticScholarConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="semantic_scholar", query_text="rate limited"))

    assert exc_info.value.error_code == ConnectorErrorCode.RATE_LIMITED


def test_normalize_paper_search_payload_rejects_non_object() -> None:
    with pytest.raises(SemanticScholarConnectorError) as exc_info:
        normalize_paper_search_payload([])

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED
