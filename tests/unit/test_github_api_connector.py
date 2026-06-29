import json

import httpx
import pytest
import respx

from job_intel.connectors.base import ConnectorStatus, SearchQuery
from job_intel.connectors.github import (
    GITHUB_TOKEN_ENV,
    GRAPHQL_ENDPOINT,
    REST_SEARCH_ISSUES_ENDPOINT,
    GitHubConnector,
    GitHubConnectorError,
    build_discussion_search_graphql_payload,
    load_github_auth_config,
)
from job_intel.db.models import ConnectorErrorCode

ISSUES_FIXTURE = "tests/fixtures/json/github/search_issues_sample.json"
DISCUSSIONS_FIXTURE = "tests/fixtures/json/github/discussions_sample.json"


def test_build_discussion_search_graphql_payload_contains_query_and_limit() -> None:
    payload = build_discussion_search_graphql_payload("agent reliability", limit=5)

    assert payload["variables"]["query"] == "agent reliability"
    assert payload["variables"]["first"] == 5
    assert "type: DISCUSSION" in payload["query"]


@respx.mock
def test_github_connector_search_normalizes_rest_response() -> None:
    with open(ISSUES_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    respx.get(REST_SEARCH_ISSUES_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = GitHubConnector(client=httpx.Client())

    results = connector.search(SearchQuery(source_id="github", query_text="tool calling", limit=2))

    assert len(results) == 2
    assert results[0].title == "Tool calling retries lose trace context"


@respx.mock
def test_github_connector_search_discussions_normalizes_graphql_response() -> None:
    with open(DISCUSSIONS_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    respx.post(GRAPHQL_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = GitHubConnector(client=httpx.Client())

    results = connector.search_discussions("agent reliability", limit=2)

    assert len(results) == 1
    assert results[0].title == "Evaluating agent tool-use reliability in production"


@respx.mock
def test_github_connector_maps_http_429_to_rate_limited() -> None:
    respx.get(REST_SEARCH_ISSUES_ENDPOINT).mock(return_value=httpx.Response(429))
    connector = GitHubConnector(client=httpx.Client())

    with pytest.raises(GitHubConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="github", query_text="rate limited"))

    assert exc_info.value.error_code == ConnectorErrorCode.RATE_LIMITED


@respx.mock
def test_github_connector_maps_non_object_payload_to_schema_changed() -> None:
    respx.get(REST_SEARCH_ISSUES_ENDPOINT).mock(return_value=httpx.Response(200, json=[]))
    connector = GitHubConnector(client=httpx.Client())

    with pytest.raises(GitHubConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="github", query_text="shape changed"))

    assert exc_info.value.error_code == ConnectorErrorCode.SCHEMA_CHANGED


@respx.mock
def test_github_connector_maps_graphql_errors_to_server_error() -> None:
    respx.post(GRAPHQL_ENDPOINT).mock(
        return_value=httpx.Response(200, json={"errors": [{"message": "bad query"}]})
    )
    connector = GitHubConnector(client=httpx.Client())

    with pytest.raises(GitHubConnectorError) as exc_info:
        connector.search_discussions("bad query")

    assert exc_info.value.error_code == ConnectorErrorCode.SERVER_ERROR


def test_load_github_auth_config_prefers_env_token(tmp_path) -> None:
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "github.token").write_text("file-token", encoding="utf-8")

    config = load_github_auth_config(
        secrets_dir=secrets_dir,
        env={GITHUB_TOKEN_ENV: "env-token"},
    )

    assert config.token == "env-token"
    assert config.has_auth is True


def test_load_github_auth_config_reads_token_file(tmp_path) -> None:
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()
    (secrets_dir / "github.token").write_text("file-token", encoding="utf-8")

    config = load_github_auth_config(secrets_dir=secrets_dir, env={})

    assert config.token == "file-token"


def test_github_healthcheck_without_token_is_degraded_without_network() -> None:
    connector = GitHubConnector()

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.DEGRADED
    assert "requires external token" in health.message


@respx.mock
def test_github_healthcheck_with_token_reports_ok() -> None:
    with open(ISSUES_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    respx.get(REST_SEARCH_ISSUES_ENDPOINT).mock(return_value=httpx.Response(200, json=payload))
    connector = GitHubConnector(token="ghp_test")

    health = connector.healthcheck()
    connector.close()

    assert health.status == ConnectorStatus.OK
    assert "normalized 2 result" in health.message
