import json

import httpx
import pytest
import respx

from job_intel.connectors.base import CommentPolicy, ConnectorStatus, SearchQuery, SourceRef
from job_intel.connectors.github import (
    GITHUB_TOKEN_ENV,
    GRAPHQL_ENDPOINT,
    REST_SEARCH_ISSUES_ENDPOINT,
    GitHubConnector,
    GitHubConnectorError,
    build_discussion_detail_graphql_payload,
    build_discussion_search_graphql_payload,
    load_github_auth_config,
)
from job_intel.db.models import ConnectorErrorCode

ISSUES_FIXTURE = "tests/fixtures/json/github/search_issues_sample.json"
DISCUSSIONS_FIXTURE = "tests/fixtures/json/github/discussions_sample.json"
ISSUE_DETAIL_FIXTURE = "tests/fixtures/json/github/issue_detail_sample.json"
DISCUSSION_DETAIL_FIXTURE = "tests/fixtures/json/github/discussion_detail_sample.json"


def test_build_discussion_search_graphql_payload_contains_query_and_limit() -> None:
    payload = build_discussion_search_graphql_payload("agent reliability", limit=5)

    assert payload["variables"]["query"] == "agent reliability"
    assert payload["variables"]["first"] == 5
    assert "type: DISCUSSION" in payload["query"]


def test_build_discussion_detail_graphql_payload_contains_repo_number_and_limit() -> None:
    payload = build_discussion_detail_graphql_payload(
        owner="openai",
        name="openai-cookbook",
        number=42,
        comment_limit=7,
    )

    assert payload["variables"] == {
        "owner": "openai",
        "name": "openai-cookbook",
        "number": 42,
        "first": 7,
    }
    assert "discussion(number: $number)" in payload["query"]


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
def test_github_connector_fetch_issue_detail_and_comments() -> None:
    with open(ISSUE_DETAIL_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    respx.get("https://api.github.com/repos/langchain-ai/langgraph/issues/321").mock(
        return_value=httpx.Response(200, json=payload["issue"])
    )
    respx.get("https://api.github.com/repos/langchain-ai/langgraph/issues/321/comments").mock(
        return_value=httpx.Response(200, json=payload["comments"])
    )
    connector = GitHubConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="github",
            canonical_url="https://github.com/langchain-ai/langgraph/issues/321",
            platform_item_id="issue:langchain-ai/langgraph#321",
        )
    )

    assert snapshot.status == "success"
    assert snapshot.fetch_mode == "api"
    assert isinstance(snapshot.raw_payload, dict)
    assert snapshot.raw_payload["issue"]["title"] == "Tool calling retries lose trace context"
    assert snapshot.raw_payload["comments"][0]["author_association"] == "MEMBER"


@respx.mock
def test_github_connector_fetch_issue_comments_respects_policy_limit() -> None:
    with open(ISSUE_DETAIL_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    route = respx.get("https://api.github.com/repos/langchain-ai/langgraph/issues/321/comments").mock(
        return_value=httpx.Response(200, json=payload["comments"])
    )
    connector = GitHubConnector(client=httpx.Client())

    comments = connector.fetch_comments(
        SourceRef(
            source_id="github",
            canonical_url="https://github.com/langchain-ai/langgraph/issues/321",
            platform_item_id="issue:langchain-ai/langgraph#321",
        ),
        CommentPolicy(top_n=5),
    )

    assert comments.partial is False
    assert comments.comments == payload["comments"]
    assert route.calls.last.request.url.params["per_page"] == "5"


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
def test_github_connector_fetch_discussion_detail_and_comments() -> None:
    with open(DISCUSSION_DETAIL_FIXTURE, encoding="utf-8") as handle:
        payload = json.load(handle)
    graphql_payload = {
        "data": {
            "repository": {
                "discussion": {
                    **payload["discussion"],
                    "comments": {
                        "totalCount": len(payload["comments"]),
                        "nodes": payload["comments"],
                    },
                }
            }
        }
    }
    respx.post(GRAPHQL_ENDPOINT).mock(return_value=httpx.Response(200, json=graphql_payload))
    connector = GitHubConnector(client=httpx.Client())

    snapshot = connector.fetch_detail(
        SourceRef(
            source_id="github",
            canonical_url="https://github.com/openai/openai-cookbook/discussions/42",
            platform_item_id="discussion:openai/openai-cookbook#42",
        )
    )

    assert snapshot.status == "success"
    assert isinstance(snapshot.raw_payload, dict)
    assert snapshot.raw_payload["discussion"]["title"] == (
        "Evaluating agent tool-use reliability in production"
    )
    assert snapshot.raw_payload["comments"][0]["authorAssociation"] == "MEMBER"


@respx.mock
def test_github_connector_maps_http_429_to_rate_limited() -> None:
    respx.get(REST_SEARCH_ISSUES_ENDPOINT).mock(return_value=httpx.Response(429))
    connector = GitHubConnector(client=httpx.Client())

    with pytest.raises(GitHubConnectorError) as exc_info:
        connector.search(SearchQuery(source_id="github", query_text="rate limited"))

    assert exc_info.value.error_code == ConnectorErrorCode.RATE_LIMITED


@respx.mock
def test_github_connector_maps_fetch_detail_404_to_not_found() -> None:
    respx.get("https://api.github.com/repos/langchain-ai/langgraph/issues/999").mock(
        return_value=httpx.Response(404)
    )
    connector = GitHubConnector(client=httpx.Client())

    with pytest.raises(GitHubConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(
                source_id="github",
                canonical_url="https://github.com/langchain-ai/langgraph/issues/999",
                platform_item_id="issue:langchain-ai/langgraph#999",
            )
        )

    assert exc_info.value.error_code == ConnectorErrorCode.NOT_FOUND


def test_github_connector_rejects_unparseable_detail_ref() -> None:
    connector = GitHubConnector(client=httpx.Client())

    with pytest.raises(GitHubConnectorError) as exc_info:
        connector.fetch_detail(
            SourceRef(
                source_id="github",
                canonical_url="https://github.com/langchain-ai/langgraph",
            )
        )

    assert exc_info.value.error_code == ConnectorErrorCode.UNSUPPORTED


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
    (secrets_dir / "github.token").write_text("\ufefffile-token", encoding="utf-8")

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
