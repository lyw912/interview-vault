import json

import httpx
import pytest
import respx

from job_intel.connectors.base import ConnectorStatus, SearchQuery, SourceRef
from job_intel.connectors.nowcoder import (
    NOWCODER_COOKIE_ENV,
    SEARCH_ENDPOINT,
    SEARCH_PAGE_URL,
    NowcoderConnector,
    NowcoderConnectorError,
    build_search_payload,
    build_search_url,
    load_nowcoder_auth_config,
)
from job_intel.db.models import ConnectorErrorCode

NOWCODER_FIXTURE = "tests/fixtures/json/nowcoder/discuss_search_sample.json"
NOWCODER_DETAIL_FIXTURE = "tests/fixtures/html/nowcoder_detail_sample.html"


def test_build_nowcoder_search_url_contains_parameters() -> None:
    url = build_search_url("后端 面经", limit=5, page=2)

    assert url.startswith(SEARCH_PAGE_URL)
    assert "query=%E5%90%8E%E7%AB%AF+" in url
    assert "type=all" in url
    assert "page=2" in url


def test_build_nowcoder_search_payload_contains_current_contract() -> None:
    payload = build_search_payload("后端 面经", page=3)

    assert payload == {
        "type": "all",
        "query": "后端 面经",
        "page": 3,
        "order": "",
        "tag": [{"id": 0}],
    }


@respx.mock
def test_nowcoder_connector_search_normalizes_http_response() -> None:
    with open(NOWCODER_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    route = respx.post(SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = NowcoderConnector(client=httpx.Client())

    results = connector.search(SearchQuery(source_id="nowcoder", query_text="后端 面经", limit=2))

    assert len(results) == 2
    assert results[0].title == "字节后端一面二面面经"
    request_payload = json.loads(route.calls.last.request.content)
    assert request_payload["query"] == "后端 面经"
    assert request_payload["type"] == "all"


@respx.mock
def test_nowcoder_connector_fetches_detail_html_from_url() -> None:
    with open(NOWCODER_DETAIL_FIXTURE, encoding="utf-8") as handle:
        html = handle.read()
    respx.get("https://www.nowcoder.com/discuss/10002").mock(
        return_value=httpx.Response(200, text=html)
    )
    connector = NowcoderConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="nowcoder",
            canonical_url="https://www.nowcoder.com/discuss/10002",
        )
    )

    assert snapshot.status == "success"
    assert snapshot.fetch_mode == "http_cookie"
    assert snapshot.raw_payload == html


@respx.mock
def test_nowcoder_connector_fetches_detail_html_from_platform_item_id() -> None:
    with open(NOWCODER_DETAIL_FIXTURE, encoding="utf-8") as handle:
        html = handle.read()
    route = respx.get("https://www.nowcoder.com/discuss/10002").mock(
        return_value=httpx.Response(200, text=html)
    )
    connector = NowcoderConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="nowcoder",
            canonical_url="https://www.nowcoder.com/discuss/placeholder",
            platform_item_id="discuss:10002",
        )
    )

    assert snapshot.status == "success"
    assert snapshot.raw_payload == html
    assert route.called


@respx.mock
def test_nowcoder_connector_fetch_detail_maps_404_to_not_found() -> None:
    respx.get("https://www.nowcoder.com/discuss/404").mock(return_value=httpx.Response(404))
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(source_id="nowcoder", canonical_url="https://www.nowcoder.com/discuss/404")
        )

    assert exc_info.value.error_code == ConnectorErrorCode.NOT_FOUND


@respx.mock
def test_nowcoder_connector_fetch_detail_maps_captcha_to_blocked() -> None:
    respx.get("https://www.nowcoder.com/discuss/10002").mock(
        return_value=httpx.Response(200, text="请完成验证码验证")
    )
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(source_id="nowcoder", canonical_url="https://www.nowcoder.com/discuss/10002")
        )

    assert exc_info.value.error_code == ConnectorErrorCode.BLOCKED_OR_CAPTCHA


@respx.mock
def test_nowcoder_connector_fetch_detail_rejects_empty_html() -> None:
    respx.get("https://www.nowcoder.com/discuss/10002").mock(
        return_value=httpx.Response(200, text="   ")
    )
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(source_id="nowcoder", canonical_url="https://www.nowcoder.com/discuss/10002")
        )

    assert exc_info.value.error_code == ConnectorErrorCode.PARSE_EMPTY


def test_nowcoder_connector_rejects_unparseable_detail_ref() -> None:
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(source_id="nowcoder", canonical_url="https://www.nowcoder.com/profile/abc")
        )

    assert exc_info.value.error_code == ConnectorErrorCode.UNSUPPORTED


@respx.mock
def test_nowcoder_connector_maps_http_429_to_rate_limited() -> None:
    respx.post(SEARCH_ENDPOINT).mock(return_value=httpx.Response(429))
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="nowcoder", query_text="rate limited"))

    assert exc_info.value.error_code == ConnectorErrorCode.RATE_LIMITED


@respx.mock
def test_nowcoder_connector_maps_non_object_payload_to_schema_changed() -> None:
    respx.post(SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=[]))
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="nowcoder", query_text="shape changed"))

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


@respx.mock
def test_nowcoder_connector_maps_non_json_response_to_schema_changed() -> None:
    respx.post(SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, text="<html></html>"))
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="nowcoder", query_text="shape changed"))

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


@respx.mock
def test_nowcoder_connector_maps_captcha_message_to_blocked() -> None:
    respx.post(SEARCH_ENDPOINT).mock(
        return_value=httpx.Response(200, json={"message": "请完成验证码验证"})
    )
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="nowcoder", query_text="blocked"))

    assert exc_info.value.error_code == ConnectorErrorCode.BLOCKED_OR_CAPTCHA


@respx.mock
def test_nowcoder_connector_maps_need_login_to_auth_required() -> None:
    respx.post(SEARCH_ENDPOINT).mock(
        return_value=httpx.Response(
            200,
            json={"success": False, "code": 999, "msg": "need login", "data": None},
        )
    )
    connector = NowcoderConnector(client=httpx.Client())

    with pytest.raises(NowcoderConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="nowcoder", query_text="login required"))

    assert exc_info.value.error_code == ConnectorErrorCode.AUTH_REQUIRED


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
        "\ufeffUser-Agent: Mozilla/5.0\n"
        "Cookie: NOWCODERUID=abc\n"
        "Referer: https://www.nowcoder.com/search\n"
        "x-requested-with: XMLHttpRequest\n",
        encoding="utf-8",
    )

    config = load_nowcoder_auth_config(secrets_dir=secrets_dir, env={})

    assert config.cookie == "NOWCODERUID=abc"
    assert config.user_agent == "Mozilla/5.0"
    assert config.headers is not None
    assert config.headers["Cookie"] == "NOWCODERUID=abc"
    assert config.headers["Referer"] == "https://www.nowcoder.com/search"
    assert config.headers["X-Requested-With"] == "XMLHttpRequest"
    connector = NowcoderConnector(headers=config.headers)
    assert connector.client.headers["X-Requested-With"] == "XMLHttpRequest"
    connector.close()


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
    respx.post(SEARCH_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = NowcoderConnector(cookie="NOWCODERUID=abc")

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.OK
    assert "normalized 2 result" in health.message


@respx.mock
def test_nowcoder_healthcheck_maps_blocked_to_degraded() -> None:
    respx.post(SEARCH_ENDPOINT).mock(
        return_value=httpx.Response(200, json={"message": "请完成验证码验证"})
    )
    connector = NowcoderConnector(cookie="NOWCODERUID=abc")

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.DEGRADED
    assert "blocked_or_captcha" in health.message
