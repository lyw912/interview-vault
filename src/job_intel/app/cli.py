from pathlib import Path

import typer
from sqlmodel import Session

from job_intel import __version__
from job_intel.config.settings import get_settings
from job_intel.connectors.github import build_github_connector_from_config
from job_intel.connectors.leetcode_discuss import build_leetcode_discuss_connector_from_config
from job_intel.connectors.nowcoder import build_nowcoder_connector_from_config
from job_intel.connectors.zhihu import build_zhihu_connector_from_config
from job_intel.db.session import get_engine, init_db
from job_intel.extraction.manual_import import ManualImportInput, import_manual_item
from job_intel.extraction.zhihu_batch_import import import_zhihu_search_json
from job_intel.knowledge.zhihu_outcomes import evaluate_zhihu_candidates

app = typer.Typer(no_args_is_help=True, help="Local job/interview intelligence tools.")


@app.callback()
def root(
    version: bool = typer.Option(False, "--version", help="Show the package version."),
) -> None:
    if version:
        typer.echo(__version__)
        raise typer.Exit()


@app.command()
def doctor() -> None:
    """Check that the CLI can load project configuration."""
    typer.echo("job-intel: ok")


@app.command("import-manual")
def import_manual(
    url: str = typer.Option(..., "--url", help="Canonical URL or local reference."),
    title: str = typer.Option(..., "--title", help="Human-readable title."),
    text: str = typer.Option(..., "--text", help="User-provided source text."),
    snippet: str = typer.Option("", "--snippet", help="Short source snippet."),
    author: str | None = typer.Option(None, "--author", help="Optional author name."),
) -> None:
    """Import a user-provided URL/source-text item without network access."""
    settings = get_settings()
    engine = get_engine(settings)
    init_db(engine)
    with Session(engine) as session:
        result = import_manual_item(
            session,
            data_dir=settings.data_dir,
            item=ManualImportInput(
                url=url,
                title=title,
                source_text=text,
                snippet=snippet,
                author=author,
            ),
        )
    status = "created" if result.created_candidate else "deduped"
    typer.echo(f"{status}: {result.candidate.id}")


@app.command("import-zhihu-search-json")
def import_zhihu_search_json_command(
    json_path: Path = typer.Option(  # noqa: B008
        ..., "--json-path", help="Path to Zhihu search_v3 JSON."
    ),
    query: str = typer.Option(..., "--query", help="Search query represented by this export."),
) -> None:
    """Import an offline Zhihu search_v3 JSON export without live network access."""
    settings = get_settings()
    engine = get_engine(settings)
    init_db(engine)
    with Session(engine) as session:
        result = import_zhihu_search_json(
            session,
            data_dir=settings.data_dir,
            json_path=json_path,
            query_text=query,
        )
    typer.echo(
        f"imported: {len(result.items)} items, "
        f"created={result.created_count}, deduped={result.deduped_count}"
    )


@app.command("healthcheck-zhihu")
def healthcheck_zhihu() -> None:
    """Check Zhihu connector readiness using repo-external cookie/header config."""
    settings = get_settings()
    connector = build_zhihu_connector_from_config(secrets_dir=settings.secrets_dir)
    try:
        health = connector.healthcheck()
    finally:
        connector.close()
    typer.echo(f"{health.source_id}: {health.status} - {health.message}")


@app.command("healthcheck-nowcoder")
def healthcheck_nowcoder() -> None:
    """Check Nowcoder connector readiness using repo-external cookie/header config."""
    settings = get_settings()
    connector = build_nowcoder_connector_from_config(secrets_dir=settings.secrets_dir)
    try:
        health = connector.healthcheck()
    finally:
        connector.close()
    typer.echo(f"{health.source_id}: {health.status} - {health.message}")


@app.command("healthcheck-leetcode-discuss")
def healthcheck_leetcode_discuss() -> None:
    """Check LeetCode Discuss connector readiness using repo-external config."""
    settings = get_settings()
    connector = build_leetcode_discuss_connector_from_config(secrets_dir=settings.secrets_dir)
    try:
        health = connector.healthcheck()
    finally:
        connector.close()
    typer.echo(f"{health.source_id}: {health.status} - {health.message}")


@app.command("healthcheck-github")
def healthcheck_github() -> None:
    """Check GitHub connector readiness using repo-external token config."""
    settings = get_settings()
    connector = build_github_connector_from_config(secrets_dir=settings.secrets_dir)
    try:
        health = connector.healthcheck()
    finally:
        connector.close()
    typer.echo(f"{health.source_id}: {health.status} - {health.message}")


@app.command("evaluate-zhihu-candidates")
def evaluate_zhihu_candidates_command() -> None:
    """Apply deterministic Zhihu candidate ratings and prep outcome fixtures."""
    settings = get_settings()
    engine = get_engine(settings)
    init_db(engine)
    with Session(engine) as session:
        outcomes = evaluate_zhihu_candidates(session)
    tier_counts: dict[str, int] = {}
    prep_count = 0
    for outcome in outcomes:
        tier = outcome.priority_decision.priority_tier.value
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        if outcome.prep_outcome is not None:
            prep_count += 1
    summary = ", ".join(f"{tier}={count}" for tier, count in sorted(tier_counts.items()))
    typer.echo(f"evaluated: {len(outcomes)} candidates, {summary}, prep_outcomes={prep_count}")


def main() -> None:
    app()
