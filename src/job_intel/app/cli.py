import typer
from sqlmodel import Session

from job_intel import __version__
from job_intel.config.settings import get_settings
from job_intel.db.session import get_engine, init_db
from job_intel.extraction.manual_import import ManualImportInput, import_manual_item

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


def main() -> None:
    app()
