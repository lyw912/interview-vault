from fastapi.testclient import TestClient
from typer.testing import CliRunner

from job_intel.app.api import app as api_app
from job_intel.app.cli import app as cli_app
from job_intel.config.settings import get_settings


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
