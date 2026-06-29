import json

import httpx
import pytest
import respx

from job_intel.connectors.base import SearchQuery
from job_intel.connectors.zhihu import (
    SEARCH_ENDPOINT,
    ZhihuConnector,
    ZhihuConnectorError,
    build_search_url,
)
from job_intel.db.models import ConnectorErrorCode


def test_build_search_url_contains_search_v3_parameters() -> None:
    url = build_search_url("AI Agent 面试", limit=5, offset=10)

    assert url.startswith(SEARCH_ENDPOINT)
    assert "q=AI+Agent+" in url
    assert "limit=5" in url
    assert "offset=10" in url


@respx.mock
def test_zhihu_connector_search_normalizes_http_response() -> None:
    with open("tests/fixtures/json/zhihu/search_v3_sample.json", encoding="utf-8") as handle:
        payload = json.load(handle)
    respx.get(SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = ZhihuConnector(client=httpx.Client())

    results = connector.search(SearchQuery(source_id="zhihu", query_text="Agent eval", limit=2))

    assert len(results) == 2
    assert results[0].title == "AI Agent 工程化面试会问什么？"


@respx.mock
def test_zhihu_connector_maps_40362_to_blocked_or_captcha() -> None:
    respx.get(SEARCH_ENDPOINT).mock(
        return_value=httpx.Response(
            200,
            json={"error": {"message": "您当前请求存在异常，暂时限制本次访问", "code": 40362}},
        )
    )
    connector = ZhihuConnector(client=httpx.Client())

    with pytest.raises(ZhihuConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="zhihu", query_text="blocked"))

    assert exc_info.value.error_code == ConnectorErrorCode.BLOCKED_OR_CAPTCHA


@respx.mock
def test_zhihu_connector_maps_http_429_to_rate_limited() -> None:
    respx.get(SEARCH_ENDPOINT).mock(return_value=httpx.Response(429))
    connector = ZhihuConnector(client=httpx.Client())

    with pytest.raises(ZhihuConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="zhihu", query_text="rate limited"))

    assert exc_info.value.error_code == ConnectorErrorCode.RATE_LIMITED


@respx.mock
def test_zhihu_connector_maps_non_object_payload_to_schema_changed() -> None:
    respx.get(SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=[]))
    connector = ZhihuConnector(client=httpx.Client())

    with pytest.raises(ZhihuConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="zhihu", query_text="shape changed"))

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED
