import json
from pathlib import Path

import httpx
import pytest
import respx

from job_intel.connectors.arxiv import (
    ARXIV_QUERY_ENDPOINT,
    ArxivConnector,
    ArxivConnectorError,
    build_arxiv_query_url,
    normalize_arxiv_atom_feed,
)
from job_intel.connectors.base import SearchQuery
from job_intel.db.models import ConnectorErrorCode

XML_FIXTURE = Path("tests/fixtures/xml/arxiv_search_sample.xml")
EXPECTED_FIXTURE = Path("tests/fixtures/json/arxiv/search_expected.json")


def test_build_arxiv_query_url_contains_search_params() -> None:
    url = build_arxiv_query_url("agent evaluation", limit=5, start=10)

    assert url.startswith(ARXIV_QUERY_ENDPOINT)
    assert "search_query=all%3Aagent+evaluation" in url
    assert "max_results=5" in url
    assert "start=10" in url


def test_normalize_arxiv_atom_feed_matches_expected_fixture() -> None:
    results = normalize_arxiv_atom_feed(XML_FIXTURE.read_text(encoding="utf-8"))
    expected = json.loads(EXPECTED_FIXTURE.read_text(encoding="utf-8"))

    simplified = [
        {
            "source_id": result.source_id,
            "title": result.title,
            "canonical_url": result.canonical_url,
            "author": result.author,
            "platform_item_id": result.raw_payload["platform_item_id"]
            if result.raw_payload
            else None,
            "primary_category": result.raw_payload["primary_category"]
            if result.raw_payload
            else None,
            "categories": result.raw_payload["categories"] if result.raw_payload else None,
            "pdf_url": result.raw_payload["pdf_url"] if result.raw_payload else None,
            "doi": result.raw_payload["doi"] if result.raw_payload else None,
        }
        for result in results
    ]

    assert simplified == expected
    assert "tool-calling agents" in results[0].snippet
    assert results[0].published_at is not None


@respx.mock
def test_arxiv_connector_search_normalizes_atom_response() -> None:
    xml = XML_FIXTURE.read_text(encoding="utf-8")
    respx.get(ARXIV_QUERY_ENDPOINT).mock(return_value=httpx.Response(200, text=xml))
    connector = ArxivConnector(client=httpx.Client())

    results = connector.search(SearchQuery(source_id="arxiv", query_text="agent evaluation"))

    assert len(results) == 2
    assert results[0].title == "Evaluating Tool-Using Agents with Production Traces"


@respx.mock
def test_arxiv_connector_maps_server_error() -> None:
    respx.get(ARXIV_QUERY_ENDPOINT).mock(return_value=httpx.Response(503))
    connector = ArxivConnector(client=httpx.Client())

    with pytest.raises(ArxivConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="arxiv", query_text="agent evaluation"))

    assert exc_info.value.error_code == ConnectorErrorCode.SERVER_ERROR


def test_normalize_arxiv_atom_feed_rejects_invalid_xml() -> None:
    with pytest.raises(ArxivConnectorError) as exc_info:
        normalize_arxiv_atom_feed("<feed>")

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED
