import json

import httpx
import pytest
import respx

from job_intel.connectors.base import ConnectorStatus, SearchQuery
from job_intel.connectors.zhihu import (
    SEARCH_ENDPOINT,
    ZHIHU_COOKIE_ENV,
    ZhihuConnector,
    ZhihuConnectorError,
    build_search_url,
    load_zhihu_auth_config,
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


def test_load_zhihu_auth_config_prefers_env_cookie(tmp_path) -> None:
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "zhihu.cookie").write_text("file-cookie", encoding="utf-8")

    config = load_zhihu_auth_config(
        secrets_dir=secrets_dir,
        env={ZHIHU_COOKIE_ENV: "env-cookie"},
    )

    assert config.cookie == "env-cookie"
    assert config.has_auth is True


def test_load_zhihu_auth_config_reads_header_file(tmp_path) -> None:
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "zhihu.headers").write_text(
        "User-Agent: Mozilla/5.0\nCookie: z_c0=abc\n",
        encoding="utf-8",
    )

    config = load_zhihu_auth_config(secrets_dir=secrets_dir, env={})

    assert config.cookie == "z_c0=abc"
    assert config.user_agent == "Mozilla/5.0"


def test_zhihu_healthcheck_without_auth_is_degraded_without_network() -> None:
    connector = ZhihuConnector()

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.DEGRADED
    assert "requires external cookie" in health.message


@respx.mock
def test_zhihu_healthcheck_with_auth_reports_ok() -> None:
    with open("tests/fixtures/json/zhihu/search_v3_sample.json", encoding="utf-8") as handle:
        payload = json.load(handle)
    respx.get(SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = ZhihuConnector(cookie="z_c0=abc")

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.OK
    assert "normalized 2 result" in health.message


@respx.mock
def test_zhihu_healthcheck_maps_blocked_to_degraded() -> None:
    respx.get(SEARCH_ENDPOINT).mock(
        return_value=httpx.Response(
            200,
            json={"error": {"message": "abnormal request", "code": 40362}},
        )
    )
    connector = ZhihuConnector(cookie="z_c0=abc")

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.DEGRADED
    assert "blocked_or_captcha" in health.message
