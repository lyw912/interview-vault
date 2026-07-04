from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlmodel import Session, select
from typer.testing import CliRunner

from job_intel.app import cli as cli_module
from job_intel.app.api import app as api_app
from job_intel.app.cli import app as cli_app
from job_intel.config.settings import get_settings
from job_intel.connectors.base import ConnectorHealth, ConnectorStatus
from job_intel.db.models import SourceHealth
from job_intel.db.session import create_db_engine


class FakeHealthConnector:
    def __init__(self, health: ConnectorHealth) -> None:
        self.health = health

    def healthcheck(self) -> ConnectorHealth:
        return self.health

    def close(self) -> None:
        return None


def test_api_healthz() -> None:
    client = TestClient(api_app)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_cli_doctor() -> None:
    runner = CliRunner()
    result = runner.invoke(cli_app, ["doctor"])
    assert result.exit_code == 0
    assert "job-intel: ok" in result.output


def test_cli_zhihu_healthcheck_reports_missing_external_config() -> None:
    runner = CliRunner()
    result = runner.invoke(cli_app, ["healthcheck-zhihu"], env={"JOB_INTEL_SECRETS_DIR": ""})
    assert result.exit_code == 0
    assert "zhihu: degraded" in result.output
    assert "requires external cookie" in result.output


def test_cli_nowcoder_healthcheck_reports_missing_external_config() -> None:
    runner = CliRunner()
    result = runner.invoke(cli_app, ["healthcheck-nowcoder"], env={"JOB_INTEL_SECRETS_DIR": ""})
    assert result.exit_code == 0
    assert "nowcoder: degraded" in result.output
    assert "requires external cookie" in result.output


def test_cli_leetcode_discuss_healthcheck_reports_missing_external_config() -> None:
    runner = CliRunner()
    result = runner.invoke(
        cli_app,
        ["healthcheck-leetcode-discuss"],
        env={"JOB_INTEL_SECRETS_DIR": ""},
    )
    assert result.exit_code == 0
    assert "leetcode_discuss: degraded" in result.output
    assert "requires external cookie" in result.output


def test_cli_github_healthcheck_reports_missing_external_token() -> None:
    runner = CliRunner()
    result = runner.invoke(
        cli_app,
        ["healthcheck-github"],
        env={"JOB_INTEL_GITHUB_TOKEN": "", "JOB_INTEL_SECRETS_DIR": ""},
    )
    assert result.exit_code == 0
    assert "github: degraded" in result.output
    assert "requires external token" in result.output


def test_cli_github_healthcheck_reads_dotenv_token(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "JOB_INTEL_GITHUB_TOKEN=dotenv-token\nJOB_INTEL_SECRETS_DIR=\n",
        encoding="utf-8",
    )
    settings = get_settings()
    assert settings.github_token == "dotenv-token"


def test_cli_cnblogs_healthcheck_reports_missing_external_token() -> None:
    runner = CliRunner()
    result = runner.invoke(
        cli_app,
        ["healthcheck-cnblogs"],
        env={"JOB_INTEL_CNBLOGS_TOKEN": "", "JOB_INTEL_SECRETS_DIR": ""},
    )
    assert result.exit_code == 0
    assert "cnblogs: degraded" in result.output
    assert "external token" in result.output


def test_cli_cnblogs_healthcheck_reads_dotenv_token(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "JOB_INTEL_CNBLOGS_TOKEN=dotenv-token\nJOB_INTEL_SECRETS_DIR=\n",
        encoding="utf-8",
    )
    settings = get_settings()
    assert settings.cnblogs_token == "dotenv-token"


def test_cli_healthcheck_all_persists_source_health(tmp_path, monkeypatch) -> None:
    checked_at = datetime(2026, 7, 4, 9, 0, tzinfo=UTC)
    database_url = f"sqlite:///{tmp_path / 'health.db'}"

    def fake_factories(_settings):
        return {
            "github": lambda: FakeHealthConnector(
                ConnectorHealth(
                    source_id="github",
                    status=ConnectorStatus.OK,
                    checked_at=checked_at,
                    message="ok",
                )
            ),
            "leetcode_discuss": lambda: FakeHealthConnector(
                ConnectorHealth(
                    source_id="leetcode_discuss",
                    status=ConnectorStatus.DEGRADED,
                    checked_at=checked_at,
                    message="blocked_or_captcha: human verification",
                )
            ),
        }

    monkeypatch.setattr(cli_module, "_configured_healthcheck_factories", fake_factories)
    runner = CliRunner()
    result = runner.invoke(
        cli_app,
        ["healthcheck-all"],
        env={"JOB_INTEL_DATABASE_URL": database_url, "JOB_INTEL_SECRETS_DIR": ""},
    )

    assert result.exit_code == 0
    assert "github: ok" in result.output
    assert "leetcode_discuss: degraded" in result.output
    assert "action=manual_review_no_auto_retry" in result.output

    engine = create_db_engine(database_url)
    with Session(engine) as session:
        rows = session.exec(select(SourceHealth)).all()

    assert {row.source_id: row.status for row in rows} == {
        "github": "healthy",
        "leetcode_discuss": "blocked",
    }


def test_cli_import_headers_from_input_file(tmp_path) -> None:
    secrets_dir = tmp_path / ".secrets"
    input_path = tmp_path / "headers.txt"
    input_path.write_text(
        """
        user-agent
        Mozilla/5.0 Test Browser
        cookie
        csrftoken=csrf-token; LEETCODE_SESSION=fake-session
        referer
        https://leetcode.cn/discuss/
        """,
        encoding="utf-8",
    )
    runner = CliRunner()
    result = runner.invoke(
        cli_app,
        ["import-headers-from-clipboard", "leetcode", "--input-path", str(input_path)],
        env={"JOB_INTEL_SECRETS_DIR": str(secrets_dir)},
    )

    assert result.exit_code == 0
    assert "imported: leetcode headers" in result.output
    assert (secrets_dir / "leetcode.headers").exists()
