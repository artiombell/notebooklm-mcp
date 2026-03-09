#!/usr/bin/env python3
"""NotebookLM MCP Server — stdio JSON-RPC for Model Context Protocol clients.

Supports standard MCP stdio framing (``Content-Length`` headers) and a
legacy line-delimited JSON mode for local debugging/tests.
"""

from __future__ import annotations

import json
import sys
from typing import Any, BinaryIO

from notebooklm_mcp import client

# ---------------------------------------------------------------------------
# MCP Tool definitions
# ---------------------------------------------------------------------------

TOOLS: list[dict[str, Any]] = [
    {
        "name": "notebooklm_login",
        "description": (
            "Trigger interactive Google login for NotebookLM. "
            "Opens a browser window. Fails gracefully in non-interactive contexts."
        ),
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "notebooklm_status",
        "description": "Check NotebookLM auth status and active notebook.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "notebooklm_auth_check",
        "description": "Run detailed NotebookLM authentication diagnostics.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "notebooklm_list_notebooks",
        "description": "List all available NotebookLM notebooks.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "notebooklm_use_notebook",
        "description": "Set the active NotebookLM notebook by ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "notebook_id": {
                    "type": "string",
                    "description": "The notebook ID to activate.",
                },
            },
            "required": ["notebook_id"],
        },
    },
    {
        "name": "notebooklm_ask",
        "description": (
            "Send a research query to the active NotebookLM notebook and return the response."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The research question to ask.",
                },
                "json_output": {
                    "type": "boolean",
                    "description": "Request JSON-formatted response.",
                    "default": False,
                },
            },
            "required": ["query"],
        },
    },
]

_HANDLERS: dict[str, Any] = {
    "notebooklm_login": lambda _args: client.login(),
    "notebooklm_status": lambda _args: client.status(),
    "notebooklm_auth_check": lambda _args: client.auth_check(),
    "notebooklm_list_notebooks": lambda _args: client.list_notebooks(),
    "notebooklm_use_notebook": lambda args: client.use_notebook(args["notebook_id"]),
    "notebooklm_ask": lambda args: client.ask(
        args["query"], json_output=args.get("json_output", False)
    ),
}

SERVER_INFO = {
    "name": "notebooklm-mcp",
    "version": "0.1.0",
}

CAPABILITIES = {"tools": {}}


def _ok(id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id, "result": result}


def _error(id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": id, "error": {"code": code, "message": message}}


def _read_message(stream: BinaryIO) -> tuple[str, bool] | None:
    """Read one JSON-RPC message.

    Returns a tuple of ``(payload_text, framed)`` where ``framed`` indicates
    whether the incoming message used ``Content-Length`` framing.
    """
    while True:
        first = stream.readline()
        if not first:
            return None
        if first in (b"\n", b"\r\n"):
            continue
        break

    if first.lower().startswith(b"content-length:"):
        try:
            length = int(first.split(b":", 1)[1].strip())
        except ValueError as exc:
            raise ValueError("invalid Content-Length header") from exc

        while True:
            header_line = stream.readline()
            if not header_line:
                raise EOFError("unexpected EOF while reading headers")
            if header_line in (b"\n", b"\r\n"):
                break

        payload = stream.read(length)
        if len(payload) != length:
            raise EOFError("unexpected EOF while reading payload")
        return payload.decode("utf-8"), True

    return first.decode("utf-8").strip(), False


def _write_message(stream: BinaryIO, response: dict[str, Any], *, framed: bool) -> None:
    payload = json.dumps(response).encode("utf-8")
    if framed:
        header = f"Content-Length: {len(payload)}\r\n\r\n".encode("utf-8")
        stream.write(header)
        stream.write(payload)
    else:
        stream.write(payload + b"\n")
    stream.flush()


def handle_request(req: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC request and return the response."""
    method = req.get("method", "")
    id_ = req.get("id")
    params = req.get("params", {})

    if id_ is None:
        return None

    if method == "initialize":
        return _ok(
            id_,
            {
                "protocolVersion": "2024-11-05",
                "serverInfo": SERVER_INFO,
                "capabilities": CAPABILITIES,
            },
        )

    if method == "tools/list":
        return _ok(id_, {"tools": TOOLS})

    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments", {})

        handler = _HANDLERS.get(tool_name)
        if handler is None:
            return _error(id_, -32601, f"Unknown tool: {tool_name}")

        try:
            result = handler(arguments)
            content = [{"type": "text", "text": result.output}]
            return _ok(id_, {"content": content, "isError": not result.success})
        except FileNotFoundError as exc:
            content = [{"type": "text", "text": str(exc)}]
            return _ok(id_, {"content": content, "isError": True})
        except Exception as exc:
            return _error(id_, -32603, f"Internal error: {exc}")

    if method == "ping":
        return _ok(id_, {})

    return _error(id_, -32601, f"Method not found: {method}")


def main() -> None:
    """Run the MCP server on stdio."""
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer

    while True:
        try:
            incoming = _read_message(stdin)
        except (UnicodeDecodeError, ValueError, EOFError):
            _write_message(stdout, _error(None, -32700, "Parse error"), framed=True)
            continue

        if incoming is None:
            break

        payload, framed = incoming
        try:
            req = json.loads(payload)
        except json.JSONDecodeError:
            _write_message(stdout, _error(None, -32700, "Parse error"), framed=framed)
            continue

        resp = handle_request(req)
        if resp is not None:
            _write_message(stdout, resp, framed=framed)


if __name__ == "__main__":
    main()