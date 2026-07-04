import asyncio
import json
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

import typer
from sqlmodel import Session

from job_intel import __version__
from job_intel.config.settings import Settings, get_settings
from job_intel.connectors.arxiv import ArxivConnector
from job_intel.connectors.base import ConnectorHealth, ConnectorStatus, SourceRef
from job_intel.connectors.base import FetchedSnapshot as ConnectorFetchedSnapshot
from job_intel.connectors.cnblogs import build_cnblogs_connector_from_config
from job_intel.connectors.github import (
    GitHubConnector,
    load_github_auth_config,
)
from job_intel.connectors.hn_algolia import HnAlgoliaConnector
from job_intel.connectors.leetcode_discuss import build_leetcode_discuss_connector_from_config
from job_intel.connectors.nowcoder import build_nowcoder_connector_from_config
from job_intel.connectors.papers_with_code import PapersWithCodeConnector
from job_intel.connectors.semantic_scholar import SemanticScholarConnector
from job_intel.connectors.zhihu import build_zhihu_connector_from_config
from job_intel.db.session import get_engine, init_db
from job_intel.extraction.github_document import create_github_extracted_document
from job_intel.extraction.manual_import import ManualImportInput, import_manual_item
from job_intel.extraction.zhihu_batch_import import import_zhihu_search_json
from job_intel.knowledge.github_items import create_github_knowledge_item
from job_intel.knowledge.zhihu_outcomes import evaluate_zhihu_candidates
from job_intel.runtime.source_health import health_policy_for, record_connector_health
from job_intel.tools.browser_login_export import TARGETS, export_login_headers
from job_intel.tools.header_import import (
    HEADER_IMPORT_TARGETS,
    import_headers_from_clipboard,
    import_headers_from_text,
)

app = typer.Typer(no_args_is_help=True, help="Local job/interview intelligence tools.")


class Healthcheckable(Protocol):
    def healthcheck(self) -> ConnectorHealth: ...

    def close(self) -> None: ...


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


@app.command("import-github-detail-json")
def import_github_detail_json_command(
    json_path: Path = typer.Option(  # noqa: B008
        ..., "--json-path", help="Path to archived GitHub issue/discussion detail JSON."
    ),
    url: str = typer.Option(..., "--url", help="Canonical GitHub issue/discussion URL."),
    candidate_id: str = typer.Option(..., "--candidate-id", help="Existing candidate id."),
) -> None:
    """Import an offline GitHub detail JSON export into snapshot/document/knowledge rows."""
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        msg = "GitHub detail JSON must be an object"
        raise typer.BadParameter(msg)
    settings = get_settings()
    engine = get_engine(settings)
    init_db(engine)
    with Session(engine) as session:
        document_result = create_github_extracted_document(
            session,
            data_dir=settings.data_dir,
            candidate_id=candidate_id,
            fetched=ConnectorFetchedSnapshot(
                source_ref=SourceRef(source_id="github", canonical_url=url),
                fetch_mode="api",
                status="success",
                raw_payload=payload,
            ),
        )
        item_result = create_github_knowledge_item(
            session,
            data_dir=settings.data_dir,
            document_id=document_result.document.id,
        )
        snapshot_id = document_result.snapshot.id
        document_id = document_result.document.id
        knowledge_item_id = item_result.knowledge_item.id
    typer.echo(
        "imported: "
        f"snapshot={snapshot_id}, "
        f"document={document_id}, "
        f"knowledge_item={knowledge_item_id}"
    )


def import_github_detail_with_connector(
    session: Session,
    *,
    data_dir: Path,
    connector: GitHubConnector,
    candidate_id: str,
    url: str,
    platform_item_id: str | None = None,
) -> tuple[str, str, str]:
    fetched = connector.fetch_detail(
        SourceRef(source_id="github", canonical_url=url, platform_item_id=platform_item_id)
    )
    document_result = create_github_extracted_document(
        session,
        data_dir=data_dir,
        candidate_id=candidate_id,
        fetched=fetched,
    )
    item_result = create_github_knowledge_item(
        session,
        data_dir=data_dir,
        document_id=document_result.document.id,
    )
    return (
        document_result.snapshot.id,
        document_result.document.id,
        item_result.knowledge_item.id,
    )


@app.command("fetch-github-detail")
def fetch_github_detail_command(
    url: str = typer.Option(..., "--url", help="Canonical GitHub issue/discussion URL."),
    candidate_id: str = typer.Option(..., "--candidate-id", help="Existing candidate id."),
    platform_item_id: str | None = typer.Option(
        None,
        "--platform-item-id",
        help="Optional platform id such as issue:owner/repo#123.",
    ),
) -> None:
    """Fetch GitHub detail via API, then archive, extract, and project it locally."""
    settings = get_settings()
    auth_config = load_github_auth_config(
        secrets_dir=settings.secrets_dir,
        env={"JOB_INTEL_GITHUB_TOKEN": settings.github_token or ""},
    )
    if not auth_config.has_auth:
        msg = (
            "fetch-github-detail requires JOB_INTEL_GITHUB_TOKEN or "
            "JOB_INTEL_SECRETS_DIR/github.token"
        )
        raise typer.BadParameter(msg)
    connector = GitHubConnector(token=auth_config.token, user_agent=auth_config.user_agent)
    engine = get_engine(settings)
    init_db(engine)
    try:
        with Session(engine) as session:
            snapshot_id, document_id, knowledge_item_id = import_github_detail_with_connector(
                session,
                data_dir=settings.data_dir,
                connector=connector,
                candidate_id=candidate_id,
                url=url,
                platform_item_id=platform_item_id,
            )
    finally:
        connector.close()
    typer.echo(
        "fetched: "
        f"snapshot={snapshot_id}, "
        f"document={document_id}, "
        f"knowledge_item={knowledge_item_id}"
    )


def _configured_healthcheck_factories(
    settings: Settings,
) -> dict[str, Callable[[], Healthcheckable]]:
    def github_factory() -> GitHubConnector:
        auth_config = load_github_auth_config(
            secrets_dir=settings.secrets_dir,
            env={"JOB_INTEL_GITHUB_TOKEN": settings.github_token or ""},
        )
        return GitHubConnector(token=auth_config.token, user_agent=auth_config.user_agent)

    return {
        "zhihu": lambda: build_zhihu_connector_from_config(secrets_dir=settings.secrets_dir),
        "nowcoder": lambda: build_nowcoder_connector_from_config(secrets_dir=settings.secrets_dir),
        "leetcode_discuss": lambda: build_leetcode_discuss_connector_from_config(
            secrets_dir=settings.secrets_dir
        ),
        "github": github_factory,
        "cnblogs": lambda: build_cnblogs_connector_from_config(
            secrets_dir=settings.secrets_dir,
            env={"JOB_INTEL_CNBLOGS_TOKEN": settings.cnblogs_token or ""},
        ),
        "arxiv": lambda: ArxivConnector(),
        "semantic_scholar": lambda: SemanticScholarConnector(),
        "papers_with_code": lambda: PapersWithCodeConnector(),
        "hn_algolia": lambda: HnAlgoliaConnector(),
    }


def _run_healthcheck(factory: Callable[[], Healthcheckable]) -> ConnectorHealth:
    connector = factory()
    try:
        return connector.healthcheck()
    finally:
        connector.close()


def _echo_health(health: ConnectorHealth, *, include_action: bool = False) -> None:
    if not include_action:
        typer.echo(f"{health.source_id}: {health.status} - {health.message}")
        return
    policy = health_policy_for(health)
    typer.echo(
        f"{health.source_id}: {health.status} - {health.message} "
        f"| action={policy.action}"
    )


@app.command("healthcheck-zhihu")
def healthcheck_zhihu() -> None:
    """Check Zhihu connector readiness using repo-external cookie/header config."""
    settings = get_settings()
    health = _run_healthcheck(_configured_healthcheck_factories(settings)["zhihu"])
    _echo_health(health)


@app.command("healthcheck-nowcoder")
def healthcheck_nowcoder() -> None:
    """Check Nowcoder connector readiness using repo-external cookie/header config."""
    settings = get_settings()
    health = _run_healthcheck(_configured_healthcheck_factories(settings)["nowcoder"])
    _echo_health(health)


@app.command("healthcheck-leetcode-discuss")
def healthcheck_leetcode_discuss() -> None:
    """Check LeetCode Discuss connector readiness using repo-external config."""
    settings = get_settings()
    health = _run_healthcheck(_configured_healthcheck_factories(settings)["leetcode_discuss"])
    _echo_health(health)


@app.command("healthcheck-github")
def healthcheck_github() -> None:
    """Check GitHub connector readiness using repo-external token config."""
    settings = get_settings()
    health = _run_healthcheck(_configured_healthcheck_factories(settings)["github"])
    _echo_health(health)


@app.command("healthcheck-cnblogs")
def healthcheck_cnblogs() -> None:
    """Check Cnblogs connector readiness using repo-external token config if available."""
    settings = get_settings()
    health = _run_healthcheck(_configured_healthcheck_factories(settings)["cnblogs"])
    _echo_health(health)


@app.command("healthcheck-all")
def healthcheck_all(
    persist: bool = typer.Option(
        True,
        "--persist/--no-persist",
        help="Persist summarized source health into SQLite.",
    ),
) -> None:
    """Check all implemented connectors and optionally persist source health."""
    settings = get_settings()
    health_results: list[ConnectorHealth] = []
    for source_id, factory in _configured_healthcheck_factories(settings).items():
        try:
            health = _run_healthcheck(factory)
        except Exception as exc:  # noqa: BLE001 - healthcheck-all must isolate source failures
            health = ConnectorHealth(
                source_id=source_id,
                status=ConnectorStatus.UNAVAILABLE,
                checked_at=datetime.now(UTC),
                message=f"healthcheck crashed: {type(exc).__name__}",
            )
        health_results.append(health)
        _echo_health(health, include_action=True)
    if not persist:
        return
    engine = get_engine(settings)
    init_db(engine)
    with Session(engine) as session:
        for health in health_results:
            record_connector_health(session, health)


@app.command("browser-login-export")
def browser_login_export_command(
    platform: str = typer.Argument(..., help=f"One of: {', '.join(sorted(TARGETS))}"),
) -> None:
    """Open a browser for manual login and export cookies as repo-local headers."""
    if platform not in TARGETS:
        raise typer.BadParameter(f"platform must be one of: {', '.join(sorted(TARGETS))}")
    settings = get_settings()
    if settings.secrets_dir is None:
        raise typer.BadParameter("JOB_INTEL_SECRETS_DIR must be configured")
    output_path = asyncio.run(
        export_login_headers(target_name=platform, secrets_dir=settings.secrets_dir)
    )
    typer.echo(f"exported: {output_path}")


@app.command("import-headers-from-clipboard")
def import_headers_from_clipboard_command(
    platform: str = typer.Argument(
        ...,
        help=f"One of: {', '.join(sorted(HEADER_IMPORT_TARGETS))}",
    ),
    input_path: Path | None = typer.Option(  # noqa: B008
        None,
        "--input-path",
        help="Read copied DevTools headers from a text file instead of the system clipboard.",
    ),
) -> None:
    """Import copied DevTools request headers into .secrets without printing credentials."""
    if platform not in HEADER_IMPORT_TARGETS:
        raise typer.BadParameter(
            f"platform must be one of: {', '.join(sorted(HEADER_IMPORT_TARGETS))}"
        )
    settings = get_settings()
    if settings.secrets_dir is None:
        raise typer.BadParameter("JOB_INTEL_SECRETS_DIR must be configured")
    try:
        if input_path is not None:
            raw = input_path.read_text(encoding="utf-8")
            output_path = import_headers_from_text(
                platform_name=platform,
                secrets_dir=settings.secrets_dir,
                raw=raw,
            )
        else:
            output_path = import_headers_from_clipboard(
                platform_name=platform,
                secrets_dir=settings.secrets_dir,
            )
    except (RuntimeError, ValueError) as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f"imported: {platform} headers -> {output_path}")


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
