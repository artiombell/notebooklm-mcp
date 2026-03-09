"""Python wrapper around the `notebooklm` CLI.

All operations shell out to the `notebooklm` command-line tool and return
structured results.  This keeps the dependency surface minimal — we only
need `notebooklm-py` installed, not its internal Python API.
"""

from __future__ import annotations


import shutil
import subprocess
from dataclasses import dataclass


@dataclass
class CLIResult:
    """Structured result from a notebooklm CLI invocation."""

    success: bool
    output: str
    exit_code: int


def _find_cli() -> str:
    """Locate the ``notebooklm`` binary on PATH."""
    path = shutil.which("notebooklm")
    if path is None:
        raise FileNotFoundError(
            "notebooklm CLI not found on PATH. "
            "Install with: pip install 'notebooklm-py[browser]'"
        )
    return path


def _run(args: list[str], *, timeout: int = 60) -> CLIResult:
    """Run a notebooklm CLI command and return a CLIResult."""
    cli = _find_cli()
    try:
        proc = subprocess.run(
            [cli, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = (proc.stdout or "") + (proc.stderr or "")
        return CLIResult(
            success=proc.returncode == 0,
            output=output.strip(),
            exit_code=proc.returncode,
        )
    except subprocess.TimeoutExpired:
        return CLIResult(success=False, output="Command timed out", exit_code=-1)


def login() -> CLIResult:
    """Trigger interactive Google login (opens browser).

    In non-interactive contexts this will fail gracefully with a clear
    error message telling the user to run ``notebooklm login`` manually.
    """
    import sys
    import os

    if not (sys.stdin.isatty() and sys.stdout.isatty()) and os.environ.get("NOTEBOOKLM_FORCE_LOGIN") != "1":
        return CLIResult(
            success=False,
            output=(
                "Interactive login required but no TTY available.\n"
                "Run manually in a terminal: notebooklm login"
            ),
            exit_code=1,
        )
    return _run(["login"], timeout=120)


def status() -> CLIResult:
    """Check auth status and active notebook."""
    return _run(["status"])


def auth_check() -> CLIResult:
    """Detailed auth diagnostics."""
    return _run(["auth", "check"])


def list_notebooks() -> CLIResult:
    """List available notebooks."""
    return _run(["list"])


def use_notebook(notebook_id: str) -> CLIResult:
    """Set the active notebook by ID."""
    if not notebook_id or not notebook_id.strip():
        return CLIResult(success=False, output="notebook_id is required", exit_code=1)
    return _run(["use", notebook_id.strip()])


def ask(query: str, *, json_output: bool = False) -> CLIResult:
    """Query the active notebook.

    Parameters
    ----------
    query:
        The research question to send.
    json_output:
        If True, request JSON-formatted response from notebooklm.
    """
    if not query or not query.strip():
        return CLIResult(success=False, output="query is required", exit_code=1)
    args = ["ask", query.strip()]
    if json_output:
        args.append("--json")
    return _run(args, timeout=120)
