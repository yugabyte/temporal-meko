"""The errors a new user hits must say where to get an account or a key."""
from __future__ import annotations

import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from temporalio.exceptions import ApplicationError

from temporal_meko import MekoPlugin
from temporal_meko.client import MekoClient, _status_of, _tool_error


def test_missing_key_stops_the_worker_at_start(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MEKO_API_KEY", raising=False)
    with pytest.raises(ValueError) as err:
        MekoPlugin(datapack_id="dp-1", agent_id="a")
    assert "https://cloud.mekodata.ai" in str(err.value)
    assert "Settings → API Keys" in str(err.value)


def test_key_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MEKO_API_KEY", "k")
    plugin = MekoPlugin(datapack_id="dp-1", agent_id="a")
    assert plugin.name() == "temporal-meko"
    assert len(plugin.meko.all()) == 4


class _Resp:
    def __init__(self, code: int) -> None:
        self.status_code = code


class _HTTPError(Exception):
    def __init__(self, code: int) -> None:
        super().__init__(f"HTTP {code}")
        self.response = _Resp(code)


@pytest.mark.skipif(sys.version_info < (3, 11), reason="BaseExceptionGroup is 3.11+")
def test_status_is_found_inside_an_exception_group() -> None:
    group = BaseExceptionGroup("task group", [ValueError("x"), _HTTPError(401)])
    assert _status_of(group) == 401
    wrapped = RuntimeError("outer")
    wrapped.__cause__ = _HTTPError(403)
    assert _status_of(wrapped) == 403
    assert _status_of(ValueError("no status")) is None


def test_unknown_datapack_is_not_retried() -> None:
    err = _tool_error("context_search", "datapack dp-9 not found", "dp-9")
    assert isinstance(err, ApplicationError)
    assert err.non_retryable
    assert "dp-9" in err.message and "https://cloud.mekodata.ai" in err.message


def test_other_tool_errors_are_retried() -> None:
    err = _tool_error("memory_add", "temporary failure", "dp-1")
    assert not err.non_retryable


class _Refuse(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - http.server's naming
        body = b'{"error": "invalid_token"}'
        self.send_response(401)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


async def test_a_rejected_key_is_reported_and_not_retried() -> None:
    # The real MCP client against a server that answers 401, as Meko does for a
    # bad key: the client hides the status, and the error must still say so.
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Refuse)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        client = MekoClient("bad-key", url=f"http://127.0.0.1:{server.server_port}/mcp")
        with pytest.raises(ApplicationError) as err:
            await client.call("datapack_list", {})
    finally:
        server.shutdown()
    assert err.value.non_retryable
    assert "Meko rejected the API key" in err.value.message
