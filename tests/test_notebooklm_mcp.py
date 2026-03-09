"""Tests for the NotebookLM MCP server and client.

All tests mock subprocess.run so they work without the notebooklm CLI.
"""

from __future__ import annotations

import io
import json
import subprocess
from unittest import mock

import pytest

from notebooklm_mcp import client
from notebooklm_mcp.server import TOOLS, _read_message, _write_message, handle_request


def _make_cp(stdout="", stderr="", returncode=0):
    return subprocess.CompletedProcess(args=["notebooklm"], stdout=stdout, stderr=stderr, returncode=returncode)


def _mock_which(path="/usr/local/bin/notebooklm"):
    return mock.patch("shutil.which", return_value=path)


def _mock_run(stdout="", stderr="", returncode=0):
    return mock.patch("subprocess.run", return_value=_make_cp(stdout, stderr, returncode))


class TestClient:
    def test_cli_not_found(self):
        with _mock_which(None):
            with pytest.raises(FileNotFoundError):
                client.ask("test")

    def test_ask_success(self):
        with _mock_which(), _mock_run(stdout="answer"):
            r = client.ask("q")
        assert r.success and r.output == "answer"

    def test_ask_empty(self):
        assert not client.ask("").success

    def test_use_empty(self):
        assert not client.use_notebook("").success

    def test_login_non_interactive(self):
        with mock.patch("sys.stdin") as si, mock.patch("sys.stdout") as so:
            si.isatty.return_value = False
            so.isatty.return_value = False
            assert not client.login().success

    def test_timeout(self):
        with _mock_which(), mock.patch("subprocess.run", side_effect=subprocess.TimeoutExpired("x", 60)):
            r = client.ask("q")
        assert not r.success and "timed out" in r.output.lower()


class TestMCPServer:
    def test_initialize(self):
        r = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert r["result"]["serverInfo"]["name"] == "notebooklm-mcp"

    def test_tools_list(self):
        r = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert len(r["result"]["tools"]) == 6

    def test_call_ask(self):
        with _mock_which(), _mock_run(stdout="42"):
            r = handle_request({
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": "notebooklm_ask", "arguments": {"query": "q"}},
            })
        assert r["result"]["content"][0]["text"] == "42"

    def test_unknown_tool(self):
        r = handle_request({
            "jsonrpc": "2.0", "id": 4, "method": "tools/call",
            "params": {"name": "nope", "arguments": {}},
        })
        assert r["error"]["code"] == -32601

    def test_all_tools_have_handlers(self):
        from notebooklm_mcp.server import _HANDLERS
        for t in TOOLS:
            assert t["name"] in _HANDLERS


class TestMessageFraming:
    def test_read_message_content_length(self):
        payload = b'{"jsonrpc":"2.0","id":1,"method":"ping"}'
        stream = io.BytesIO(
            f"Content-Length: {len(payload)}\r\n\r\n".encode("utf-8") + payload
        )

        message, framed = _read_message(stream)
        assert framed is True
        assert json.loads(message)["method"] == "ping"

    def test_write_message_content_length(self):
        stream = io.BytesIO()
        _write_message(stream, {"jsonrpc": "2.0", "id": 1, "result": {}}, framed=True)

        raw = stream.getvalue()
        header, payload = raw.split(b"\r\n\r\n", 1)
        assert header.startswith(b"Content-Length:")
        assert int(header.split(b":", 1)[1].strip()) == len(payload)
        assert json.loads(payload.decode("utf-8"))["id"] == 1

    def test_write_message_line_mode(self):
        stream = io.BytesIO()
        _write_message(stream, {"jsonrpc": "2.0", "id": 2, "result": {}}, framed=False)

        raw = stream.getvalue()
        assert raw.endswith(b"\n")
        assert json.loads(raw.decode("utf-8").strip())["id"] == 2