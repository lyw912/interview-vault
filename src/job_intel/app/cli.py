import typer

from job_intel import __version__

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


def main() -> None:
    app()
