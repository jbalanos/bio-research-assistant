"""Main CLI entry point for Bio Research Assistant."""

import click
from .ingest import ingest


@click.group()
@click.version_option(version="0.1.0", prog_name="bra")
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
def app(verbose):
    """Bio Research Assistant CLI - Test pipeline components individually."""
    if verbose:
        click.echo("Verbose mode enabled")


app.add_command(ingest)


if __name__ == "__main__":
    app()