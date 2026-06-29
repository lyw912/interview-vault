from fastapi.testclient import TestClient
from typer.testing import CliRunner

from job_intel.app.api import app as api_app
from job_intel.app.cli import app as cli_app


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
