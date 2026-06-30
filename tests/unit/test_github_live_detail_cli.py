import json
from pathlib import Path

import httpx
from sqlmodel import Session, select
from typer.testing import CliRunner

from job_intel.app.cli import app as cli_app
from job_intel.app.cli import import_github_detail_with_connector
from job_intel.connectors.github import GitHubConnector
from job_intel.db.models import (
    AuthMode,
    Candidate,
    DiscoveryResult,
    ExtractedDocument,
    KnowledgeItem,
    Level,
    Source,
    SourceType,
)
from job_intel.db.session import create_db_engine, init_db

FIXTURE_PATH = Path("tests/fixtures/json/github/issue_detail_sample.json")


def build_session(tmp_path: Path) -> Session:
    engine = create_db_engine(f"sqlite:///{tmp_path / 'github-live-cli.db'}")
    init_db(engine)
    return Session(engine)


def seed_candidate(session: Session) -> Candidate:
    source = Source(
        id="github",
        name="GitHub",
        type=SourceType.GITHUB,
        connector="github",
        auth_mode=AuthMode.API_KEY,
        default_priority=Level.MEDIUM,
        risk_level=Level.LOW,
    )
    discovery = DiscoveryResult(
        id="discovery-github",
        source_id="github",
        platform_item_id="issue:langchain-ai/langgraph#321",
        canonical_url="https://github.com/langchain-ai/langgraph/issues/321",
        title="Tool calling retries lose trace context",
    )
    candidate = Candidate(
        id="candidate-github",
        discovery_result_id=discovery.id,
        dedupe_key="url:candidate-github",
    )
    session.add(source)
    session.add(discovery)
    session.add(candidate)
    session.commit()
    session.refresh(candidate)
    return candidate


def mocked_github_connector() -> GitHubConnector:
    payload = json.loads(FIXTURE_PATH.read_text("utf-8"))

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/langchain-ai/langgraph/issues/321":
            return httpx.Response(200, json=payload["issue"])
        if request.url.path == "/repos/langchain-ai/langgraph/issues/321/comments":
            return httpx.Response(200, json=payload["comments"])
        return httpx.Response(404)

    return GitHubConnector(client=httpx.Client(transport=httpx.MockTransport(handler)))


def test_import_github_detail_with_connector_uses_mocked_api(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    with build_session(tmp_path) as session:
        candidate = seed_candidate(session)
        connector = mocked_github_connector()

        try:
            snapshot_id, document_id, knowledge_item_id = import_github_detail_with_connector(
                session,
                data_dir=data_dir,
                connector=connector,
                candidate_id=candidate.id,
                url="https://github.com/langchain-ai/langgraph/issues/321",
                platform_item_id="issue:langchain-ai/langgraph#321",
            )
        finally:
            connector.close()
        documents = session.exec(select(ExtractedDocument)).all()
        items = session.exec(select(KnowledgeItem)).all()

    assert snapshot_id
    assert document_id
    assert knowledge_item_id
    assert len(documents) == 1
    assert len(items) == 1
    assert (data_dir / documents[0].structured_json_path).exists()


def test_cli_fetch_github_detail_requires_external_token(tmp_path: Path) -> None:
    runner = CliRunner()
    db_path = tmp_path / "cli.db"

    result = runner.invoke(
        cli_app,
        [
            "fetch-github-detail",
            "--url",
            "https://github.com/langchain-ai/langgraph/issues/321",
            "--candidate-id",
            "candidate-github",
        ],
        env={
            "JOB_INTEL_DATABASE_URL": f"sqlite:///{db_path}",
            "JOB_INTEL_GITHUB_TOKEN": "",
            "JOB_INTEL_SECRETS_DIR": "",
        },
    )

    assert result.exit_code != 0
    assert "requires JOB_INTEL_GITHUB_TOKEN" in result.output
