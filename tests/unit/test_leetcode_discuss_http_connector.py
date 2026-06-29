import json

import httpx
import pytest
import respx

from job_intel.connectors.base import ConnectorStatus, SearchQuery
from job_intel.connectors.leetcode_discuss import (
    GRAPHQL_ENDPOINT,
    LEETCODE_COOKIE_ENV,
    LeetCodeDiscussConnector,
    LeetCodeDiscussConnectorError,
    build_discuss_search_graphql_payload,
    load_leetcode_auth_config,
)
from job_intel.db.models import ConnectorErrorCode

LEETCODE_FIXTURE = "tests/fixtures/json/leetcode/discuss_topics_sample.json"


def test_build_discuss_search_graphql_payload_contains_query_and_limit() -> None:
    payload = build_discuss_search_graphql_payload("backend interview", limit=5)

    assert payload["operationName"] == "ugcArticleDiscussionArticles"
    assert payload["variables"]["query"] == "backend interview"
    assert payload["variables"]["first"] == 5
    assert "ugcArticleDiscussionArticles" in payload["query"]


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
def test_leetcode_discuss_connector_maps_graphql_errors_to_server_error() -> None:
    respx.post(GRAPHQL_ENDPOINT).mock(
        return_value=httpx.Response(200, json={"errors": [{"message": "blocked"}]})
    )
    connector = LeetCodeDiscussConnector(client=httpx.Client())

    with pytest.raises(LeetCodeDiscussConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="leetcode_discuss", query_text="blocked"))

    assert exc_info.value.error_code == ConnectorErrorCode.SERVER_ERROR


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
        "User-Agent: Mozilla/5.0\nCookie: LEETCODE_SESSION=abc\n",
        encoding="utf-8",
    )

    config = load_leetcode_auth_config(secrets_dir=secrets_dir, env={})

    assert config.cookie == "LEETCODE_SESSION=abc"
    assert config.user_agent == "Mozilla/5.0"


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
