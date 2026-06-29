import json

import httpx
import pytest
import respx

from job_intel.connectors.base import ConnectorStatus, SearchQuery
from job_intel.connectors.nowcoder import (
    NOWCODER_COOKIE_ENV,
    SEARCH_ENDPOINT,
    NowcoderConnector,
    NowcoderConnectorError,
    build_search_url,
    load_nowcoder_auth_config,
)
from job_intel.db.models import ConnectorErrorCode

NOWCODER_FIXTURE = "tests/fixtures/json/nowcoder/discuss_search_sample.json"


def test_build_nowcoder_search_url_contains_parameters() -> None:
    url = build_search_url("后端 面经", limit=5, page=2)

    assert url.startswith(SEARCH_ENDPOINT)
    assert "query=%E5%90%8E%E7%AB%AF+" in url
    assert "type=post" in url
    assert "size=5" in url
    assert "page=2" in url


@respx.mock
def test_nowcoder_connector_search_normalizes_http_response() -> None:
    with open(NOWCODER_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    respx.get(SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = NowcoderConnector(client=httpx.Client())

    results = connector.search(SearchQuery(source_id="nowcoder", query_text="后端 面经", limit=2))

    assert len(results) == 2
    assert results[0].title == "字节后端一面二面面经"


@respx.mock
def test_nowcoder_connector_maps_http_429_to_rate_limited() -> None:
    respx.get(SEARCH_ENDPOINT).mock(return_value=httpx.Response(429))
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="nowcoder", query_text="rate limited"))

    assert exc_info.value.error_code == ConnectorErrorCode.RATE_LIMITED


@respx.mock
def test_nowcoder_connector_maps_non_object_payload_to_schema_changed() -> None:
    respx.get(SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=[]))
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="nowcoder", query_text="shape changed"))

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


@respx.mock
def test_nowcoder_connector_maps_captcha_message_to_blocked() -> None:
    respx.get(SEARCH_ENDPOINT).mock(
        return_value=httpx.Response(200, json={"message": "请完成验证码验证"})
    )
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="nowcoder", query_text="blocked"))

    assert exc_info.value.error_code == ConnectorErrorCode.BLOCKED_OR_CAPTCHA


def test_load_nowcoder_auth_config_prefers_env_cookie(tmp_path) -> None:
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "nowcoder.cookie").write_text("file-cookie", encoding="utf-8")

    config = load_nowcoder_auth_config(
        secrets_dir=secrets_dir,
        env={NOWCODER_COOKIE_ENV: "env-cookie"},
    )

    assert config.cookie == "env-cookie"
    assert config.has_auth is True


def test_load_nowcoder_auth_config_reads_header_file(tmp_path) -> None:
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "nowcoder.headers").write_text(
        "User-Agent: Mozilla/5.0\nCookie: NOWCODERUID=abc\n",
        encoding="utf-8",
    )

    config = load_nowcoder_auth_config(secrets_dir=secrets_dir, env={})

    assert config.cookie == "NOWCODERUID=abc"
    assert config.user_agent == "Mozilla/5.0"


def test_nowcoder_healthcheck_without_auth_is_degraded_without_network() -> None:
    connector = NowcoderConnector()

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.DEGRADED
    assert "requires external cookie" in health.message


@respx.mock
def test_nowcoder_healthcheck_with_auth_reports_ok() -> None:
    with open(NOWCODER_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    respx.get(SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = NowcoderConnector(cookie="NOWCODERUID=abc")

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.OK
    assert "normalized 2 result" in health.message


@respx.mock
def test_nowcoder_healthcheck_maps_blocked_to_degraded() -> None:
    respx.get(SEARCH_ENDPOINT).mock(
        return_value=httpx.Response(200, json={"message": "请完成验证码验证"})
    )
    connector = NowcoderConnector(cookie="NOWCODERUID=abc")

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.DEGRADED
    assert "blocked_or_captcha" in health.message
