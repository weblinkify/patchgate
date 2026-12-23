"""PatchGate command line. The composition root: the only module that wires the parts together."""

from __future__ import annotations

import typer

from patchgate import __version__

app = typer.Typer(
    no_args_is_help=True,
    add_completion=False,
    help="PatchGate: an AI harness for .NET delivery.",
)


@app.callback()
def main() -> None:
    """PatchGate: an AI harness for .NET delivery."""


@app.command()
def version() -> None:
    """Print the PatchGate version."""
    typer.echo(__version__)


if __name__ == "__main__":  # pragma: no cover
    app()
