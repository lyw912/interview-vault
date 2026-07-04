import json

import httpx
import pytest
import respx

from job_intel.connectors.base import ConnectorStatus, SearchQuery, SourceRef
from job_intel.connectors.leetcode_discuss import (
    GRAPHQL_ENDPOINT,
    LEETCODE_COOKIE_ENV,
    LeetCodeDiscussConnector,
    LeetCodeDiscussConnectorError,
    build_discuss_detail_graphql_payload,
    build_discuss_search_graphql_payload,
    load_leetcode_auth_config,
)
from job_intel.db.models import ConnectorErrorCode

LEETCODE_FIXTURE = "tests/fixtures/json/leetcode/discuss_topics_sample.json"
LEETCODE_DETAIL_FIXTURE = "tests/fixtures/json/leetcode/detail_sample.json"


def test_build_discuss_search_graphql_payload_contains_query_and_limit() -> None:
    payload = build_discuss_search_graphql_payload("backend interview", limit=5)

    assert payload["operationName"] == "discussPostItems"
    assert payload["variables"]["query"] == "backend interview"
    assert payload["variables"]["isFeatured"] is False
    assert payload["variables"]["pageNum"] == 0
    assert "qaQuestionList" in payload["query"]


def test_build_discuss_detail_graphql_payload_contains_topic_id() -> None:
    payload = build_discuss_detail_graphql_payload("10001")

    assert payload["operationName"] == "ugcArticleDiscussionArticle"
    assert payload["variables"]["id"] == "10001"
    assert "ugcArticleDiscussionArticle" in payload["query"]


@respx.mock
def test_leetcode_discuss_connector_search_normalizes_graphql_response() -> None:
    with open(LEETCODE_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    respx.post(GRAPHQL_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    results = connector.search(
        SearchQuery(source_id="leetcode_discuss", query_text="backend interview", limit=2)
    )

    assert len(results) == 2
    assert results[0].title == "TikTok Backend Interview Experience"


@respx.mock
def test_leetcode_discuss_connector_fetches_detail_json_from_url() -> None:
    with open(LEETCODE_DETAIL_FIXTURE, encoding="utf-8") as handle:
        detail = json.load(handle)
    respx.post(GRAPHQL_ENDPOINT).mock(
        return_value=httpx.Response(
            200,
            json={"data": {"ugcArticleDiscussionArticle": detail}},
        )
    )
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="leetcode_discuss",
            canonical_url=(
                "https://leetcode.cn/discuss/interview-experience/10001/"
                "tiktok-backend-interview-experience"
            ),
        )
    )

    assert snapshot.status == "success"
    assert snapshot.fetch_mode == "api"
    assert snapshot.raw_payload == detail


@respx.mock
def test_leetcode_discuss_connector_fetches_detail_json_from_platform_item_id() -> None:
    with open(LEETCODE_DETAIL_FIXTURE, encoding="utf-8") as handle:
        detail = json.load(handle)
    route = respx.post(GRAPHQL_ENDPOINT).mock(
        return_value=httpx.Response(
            200,
            json={"data": {"article": detail}},
        )
    )
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="leetcode_discuss",
            canonical_url="https://leetcode.cn/discuss/interview-experience/placeholder",
            platform_item_id="topic:10001",
        )
    )

    assert snapshot.status == "success"
    assert snapshot.raw_payload == detail
    assert route.calls.last.request.url == GRAPHQL_ENDPOINT


@respx.mock
def test_leetcode_discuss_connector_fetch_detail_maps_missing_article_to_not_found() -> None:
    respx.post(GRAPHQL_ENDPOINT).mock(
        return_value=httpx.Response(200, json={"data": {"ugcArticleDiscussionArticle": None}})
    )
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    with pytest.raises(LeetCodeDiscussConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(
                source_id="leetcode_discuss",
                canonical_url="https://leetcode.cn/discuss/interview-experience/404/missing",
            )
        )

    assert exc_info.value.error_code == ConnectorErrorCode.NOT_FOUND


@respx.mock
def test_leetcode_discuss_connector_fetch_detail_maps_schema_changed() -> None:
    respx.post(GRAPHQL_ENDPOINT).mock(return_value=httpx.Response(200, json=[]))
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    with pytest.raises(LeetCodeDiscussConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(
                source_id="leetcode_discuss",
                canonical_url="https://leetcode.cn/discuss/interview-experience/10001/topic",
            )
        )

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


def test_leetcode_discuss_connector_rejects_unparseable_detail_ref() -> None:
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    with pytest.raises(LeetCodeDiscussConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(source_id="leetcode_discuss", canonical_url="https://leetcode.com/problems")
        )

    assert exc_info.value.error_code == ConnectorErrorCode.UNSUPPORTED


@respx.mock
def test_leetcode_discuss_connector_maps_http_429_to_rate_limited() -> None:
    respx.post(GRAPHQL_ENDPOINT).mock(return_value=httpx.Response(429))
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    with pytest.raises(LeetCodeDiscussConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="leetcode_discuss", query_text="rate limited"))

    assert exc_info.value.error_code == ConnectorErrorCode.RATE_LIMITED


@respx.mock
def test_leetcode_discuss_connector_maps_non_object_payload_to_schema_changed() -> None:
    respx.post(GRAPHQL_ENDPOINT).mock(return_value=httpx.Response(200, json=[]))
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    with pytest.raises(LeetCodeDiscussConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="leetcode_discuss", query_text="shape changed"))

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


@respx.mock
def test_leetcode_discuss_connector_maps_blocked_graphql_error_to_captcha() -> None:
    respx.post(GRAPHQL_ENDPOINT).mock(
        return_value=httpx.Response(
            200,
            json={"errors": [{"message": "human verification blocked"}]},
        )
    )
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    with pytest.raises(LeetCodeDiscussConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="leetcode_discuss", query_text="blocked"))

    assert exc_info.value.error_code == ConnectorErrorCode.BLOCKED_OR_CAPTCHA


@respx.mock
def test_leetcode_discuss_connector_maps_login_error_to_auth_required() -> None:
    respx.post(GRAPHQL_ENDPOINT).mock(
        return_value=httpx.Response(200, json={"errors": [{"message": "please login"}]})
    )
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    with pytest.raises(LeetCodeDiscussConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="leetcode_discuss", query_text="login"))

    assert exc_info.value.error_code == ConnectorErrorCode.AUTH_REQUIRED


@respx.mock
def test_leetcode_discuss_connector_maps_missing_field_error_to_schema_changed() -> None:
    respx.post(GRAPHQL_ENDPOINT).mock(
        return_value=httpx.Response(
            200,
            json={"errors": [{"message": "Cannot query field oldField on type Query."}]},
        )
    )
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    with pytest.raises(LeetCodeDiscussConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="leetcode_discuss", query_text="schema"))

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


def test_load_leetcode_auth_config_prefers_env_cookie(tmp_path) -> None:
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "leetcode.cookie").write_text("file-cookie", encoding="utf-8")

    config = load_leetcode_auth_config(
        secrets_dir=secrets_dir,
        env={LEETCODE_COOKIE_ENV: "env-cookie"},
    )

    assert config.cookie == "env-cookie"
    assert config.has_auth is True


def test_load_leetcode_auth_config_reads_header_file(tmp_path) -> None:
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "leetcode.headers").write_text(
        "\ufeffUser-Agent: Mozilla/5.0\n"
        "Cookie: LEETCODE_SESSION=abc; csrftoken=csrf-token\n"
        "Referer: https://leetcode.cn/discuss/interview-experience\n"
        "x-csrftoken: csrf-token\n",
        encoding="utf-8",
    )

    config = load_leetcode_auth_config(secrets_dir=secrets_dir, env={})

    assert config.cookie == "LEETCODE_SESSION=abc; csrftoken=csrf-token"
    assert config.user_agent == "Mozilla/5.0"
    assert config.headers is not None
    assert config.headers["Cookie"] == "LEETCODE_SESSION=abc; csrftoken=csrf-token"
    assert config.headers["Referer"] == "https://leetcode.cn/discuss/interview-experience"
    assert config.headers["X-Csrftoken"] == "csrf-token"
    connector = LeetCodeDiscussConnector(headers=config.headers)
    assert connector.client.headers["X-Csrftoken"] == "csrf-token"
    connector.close()


def test_leetcode_discuss_healthcheck_without_auth_is_degraded_without_network() -> None:
    connector = LeetCodeDiscussConnector()

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.DEGRADED
    assert "requires external cookie" in health.message


@respx.mock
def test_leetcode_discuss_healthcheck_with_auth_reports_ok() -> None:
    with open(LEETCODE_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    respx.post(GRAPHQL_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = LeetCodeDiscussConnector(cookie="LEETCODE_SESSION=abc")

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.OK
    assert "normalized 2 result" in health.message
