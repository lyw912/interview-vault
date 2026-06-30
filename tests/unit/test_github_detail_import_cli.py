from pathlib import Path

from sqlmodel import Session, select
from typer.testing import CliRunner

from job_intel.app.cli import app as cli_app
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


def seed_candidate(db_path: Path) -> str:
    engine = create_db_engine(f"sqlite:///{db_path}")
    init_db(engine)
    with Session(engine) as session:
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
    return "candidate-github"


def test_cli_import_github_detail_json_creates_document_and_knowledge_item(tmp_path: Path) -> None:
    runner = CliRunner()
    db_path = tmp_path / "cli-github.db"
    data_dir = tmp_path / "cli-data"
    candidate_id = seed_candidate(db_path)

    result = runner.invoke(
        cli_app,
        [
            "import-github-detail-json",
            "--json-path",
            str(FIXTURE_PATH),
            "--url",
            "https://github.com/langchain-ai/langgraph/issues/321",
            "--candidate-id",
            candidate_id,
        ],
        env={
            "JOB_INTEL_DATABASE_URL": f"sqlite:///{db_path}",
            "JOB_INTEL_DATA_DIR": str(data_dir),
        },
    )

    assert result.exit_code == 0
    assert "imported: snapshot=" in result.output
    assert "knowledge_item=" in result.output

    engine = create_db_engine(f"sqlite:///{db_path}")
    with Session(engine) as session:
        documents = session.exec(select(ExtractedDocument)).all()
        items = session.exec(select(KnowledgeItem)).all()

    assert len(documents) == 1
    assert len(items) == 1
    assert (data_dir / documents[0].structured_json_path).exists()
