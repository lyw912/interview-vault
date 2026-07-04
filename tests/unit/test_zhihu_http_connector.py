import json

import httpx
import pytest
import respx

from job_intel.connectors.base import ConnectorStatus, SearchQuery, SourceRef
from job_intel.connectors.zhihu import (
    ANSWER_DETAIL_ENDPOINT,
    ARTICLE_DETAIL_ENDPOINT,
    QUESTION_DETAIL_ENDPOINT,
    SEARCH_ENDPOINT,
    ZHIHU_COOKIE_ENV,
    ZhihuConnector,
    ZhihuConnectorError,
    build_detail_url,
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


def test_build_detail_url_supports_known_item_types() -> None:
    assert build_detail_url("answer", "123") == f"{ANSWER_DETAIL_ENDPOINT}/123"
    assert build_detail_url("article", "456") == f"{ARTICLE_DETAIL_ENDPOINT}/456"
    assert build_detail_url("question", "789") == f"{QUESTION_DETAIL_ENDPOINT}/789"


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
def test_zhihu_connector_fetches_answer_detail_json() -> None:
    payload = {
        "id": 123,
        "type": "answer",
        "question": {"title": "AI Agent 工程化面试会问什么？"},
        "content": "RAG eval and tool calling failures.",
    }
    respx.get(f"{ANSWER_DETAIL_ENDPOINT}/123").mock(return_value=httpx.Response(200, json=payload))
    connector = ZhihuConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="zhihu",
            canonical_url="https://www.zhihu.com/question/1/answer/123",
            platform_item_id="answer:123",
        )
    )

    assert snapshot.status == "success"
    assert snapshot.fetch_mode == "api"
    assert snapshot.raw_payload == payload


@respx.mock
def test_zhihu_connector_fetches_article_detail_json() -> None:
    payload = {"id": 456, "type": "article", "title": "Go runtime pprof 复盘"}
    respx.get(f"{ARTICLE_DETAIL_ENDPOINT}/456").mock(return_value=httpx.Response(200, json=payload))
    connector = ZhihuConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="zhihu",
            canonical_url="https://zhuanlan.zhihu.com/p/456",
            platform_item_id="article:456",
        )
    )

    assert snapshot.raw_payload == payload


@respx.mock
def test_zhihu_connector_fetches_question_detail_json() -> None:
    payload = {"id": 789, "type": "question", "title": "如何准备后端面试？"}
    respx.get(f"{QUESTION_DETAIL_ENDPOINT}/789").mock(
        return_value=httpx.Response(200, json=payload)
    )
    connector = ZhihuConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="zhihu",
            canonical_url="https://www.zhihu.com/question/789",
            platform_item_id="question:789",
        )
    )

    assert snapshot.raw_payload == payload


@respx.mock
def test_zhihu_connector_fetch_detail_maps_40362_to_blocked() -> None:
    respx.get(f"{ANSWER_DETAIL_ENDPOINT}/123").mock(
        return_value=httpx.Response(
            200,
            json={"error": {"message": "abnormal request", "code": 40362}},
        )
    )
    connector = ZhihuConnector(client=httpx.Client())

    with pytest.raises(ZhihuConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(
                source_id="zhihu",
                canonical_url="https://www.zhihu.com/question/1/answer/123",
                platform_item_id="answer:123",
            )
        )

    assert exc_info.value.error_code == ConnectorErrorCode.BLOCKED_OR_CAPTCHA


@respx.mock
def test_zhihu_connector_fetch_detail_maps_404_to_not_found() -> None:
    respx.get(f"{ANSWER_DETAIL_ENDPOINT}/404").mock(return_value=httpx.Response(404))
    connector = ZhihuConnector(client=httpx.Client())

    with pytest.raises(ZhihuConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(
                source_id="zhihu",
                canonical_url="https://www.zhihu.com/question/1/answer/404",
                platform_item_id="answer:404",
            )
        )

    assert exc_info.value.error_code == ConnectorErrorCode.NOT_FOUND


@respx.mock
def test_zhihu_connector_fetch_detail_maps_non_object_payload_to_schema_changed() -> None:
    respx.get(f"{ANSWER_DETAIL_ENDPOINT}/123").mock(return_value=httpx.Response(200, json=[]))
    connector = ZhihuConnector(client=httpx.Client())

    with pytest.raises(ZhihuConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(
                source_id="zhihu",
                canonical_url="https://www.zhihu.com/question/1/answer/123",
                platform_item_id="answer:123",
            )
        )

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


def test_zhihu_connector_rejects_unparseable_detail_ref() -> None:
    connector = ZhihuConnector(client=httpx.Client())

    with pytest.raises(ZhihuConnectorError) as exc_info:
        connector.fetch_detail(SourceRef(source_id="zhihu", canonical_url="https://www.zhihu.com"))

    assert exc_info.value.error_code == ConnectorErrorCode.UNSUPPORTED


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
        "\ufeffUser-Agent: Mozilla/5.0\n"
        "Cookie: z_c0=abc\n"
        "Referer: https://www.zhihu.com/search\n"
        "x-zse-96: 2.0_test\n",
        encoding="utf-8",
    )

    config = load_zhihu_auth_config(secrets_dir=secrets_dir, env={})

    assert config.cookie == "z_c0=abc"
    assert config.user_agent == "Mozilla/5.0"
    assert config.headers is not None
    assert config.headers["Cookie"] == "z_c0=abc"
    assert config.headers["Referer"] == "https://www.zhihu.com/search"
    assert config.headers["X-Zse-96"] == "2.0_test"
    connector = ZhihuConnector(headers=config.headers)
    assert connector.client.headers["X-Zse-96"] == "2.0_test"
    connector.close()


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
