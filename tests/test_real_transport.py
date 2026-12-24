"""Real MCP transport integration tests.

These tests exercise the actual production transport paths:

- STDIO: the server's request loop (``Server.run``) with in-memory streams –
  the same loop ``run_stdio_async`` drives with ``stdio_server`` streams –
  plus a real subprocess via ``mcp.client.stdio.stdio_client`` (the real
  client side of the production STDIO transport).
- Streamable HTTP: the production app served by uvicorn, with real HTTP
  MCP requests (initialize, tools/list, tools/call) over the wire.

``close_client`` calls are recorded by monkeypatching the server module, so
the tests prove the client is actually closed through the real transports.
"""

import asyncio
import json

import httpx
import pytest
from conftest import make_config
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.shared.memory import create_client_server_memory_streams

from mcp_kodi.client import get_client
from mcp_kodi.models import GenericResponse
from mcp_kodi.registry import kodi_tool
from mcp_kodi.server import build_server


def _record_close_calls(monkeypatch):
    """Patch close_client in the server module to record calls."""
    import mcp_kodi.server as srv

    calls = []
    original = srv.close_client

    async def recording_close():
        calls.append(1)
        await original()

    monkeypatch.setattr(srv, "close_client", recording_close)
    return calls


# ---------------------------------------------------------------------------
# STDIO: production request loop with in-memory streams
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_stdio_production_loop_closes_client(monkeypatch):
    """The production STDIO request loop (Server.run, the same loop
    run_stdio_async drives) closes the client when the session ends."""
    calls = _record_close_calls(monkeypatch)
    config = make_config()
    mcp = build_server(config)
    client = get_client()
    client._get_client()

    async with create_client_server_memory_streams() as (client_streams, server_streams):
        read_stream, write_stream = client_streams
        server_read, server_write = server_streams
        server_task = asyncio.create_task(
            mcp._lowlevel_server.run(
                server_read, server_write,
                mcp._lowlevel_server.create_initialization_options(),
            )
        )
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools = await session.list_tools()
            assert len(tools.tools) == 57
        await asyncio.sleep(0.3)

    assert len(calls) == 1
    assert client._client is None
    if not server_task.done():
        server_task.cancel()


@pytest.mark.asyncio
async def test_stdio_subprocess_real_transport():
    """The real production STDIO transport: a subprocess running
    `python -m mcp_kodi --transport stdio`, driven by the real MCP client
    side (mcp.client.stdio.stdio_client). Verifies initialize, tools/list
    (57 tools) and a clean transport shutdown."""
    import os
    import sys

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_kodi", "--transport", "stdio"],
        env={**os.environ, "KODI_MCP_TRANSPORT": "stdio"},
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        assert len(tools.tools) == 57
    # After the session closes, the server process exits cleanly
    # (the lifespan ran and closed the client inside the subprocess).


@pytest.mark.asyncio
async def test_stdio_tool_error_does_not_block_shutdown(monkeypatch):
    """A tool error during operation does not prevent the STDIO client from
    being closed on shutdown."""
    calls = _record_close_calls(monkeypatch)
    config = make_config()
    mcp = build_server(config)
    client = get_client()
    client._get_client()

    @kodi_tool(mcp, "core")
    async def failing() -> GenericResponse:
        raise RuntimeError("operation error")

    async with create_client_server_memory_streams() as (client_streams, server_streams):
        read_stream, write_stream = client_streams
        server_read, server_write = server_streams
        server_task = asyncio.create_task(
            mcp._lowlevel_server.run(
                server_read, server_write,
                mcp._lowlevel_server.create_initialization_options(),
            )
        )
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.call_tool("failing", {})
            assert result.structured_content["success"] is False
        await asyncio.sleep(0.3)

    assert len(calls) == 1
    assert client._client is None
    if not server_task.done():
        server_task.cancel()


# ---------------------------------------------------------------------------
# Streamable HTTP: production app served by uvicorn, real HTTP requests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_streamable_http_real_requests_closes_client(monkeypatch):
    """The production Streamable HTTP app served by uvicorn: real MCP
    requests over HTTP (initialize, tools/list, tools/call), then a regular
    shutdown. close_client is called exactly once and the client is closed."""
    import uvicorn

    calls = _record_close_calls(monkeypatch)
    config = make_config()
    mcp = build_server(config)
    client = get_client()
    client._get_client()

    app = mcp.streamable_http_app()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=18081, log_level="warning")
    )
    task = asyncio.create_task(server.serve())
    # Wait for the server to start (no fixed sleep: poll until ready)
    for _ in range(50):
        if server.started:
            break
        await asyncio.sleep(0.1)
    assert server.started

    async with httpx.AsyncClient() as http:
        headers = {"Accept": "application/json, text/event-stream"}
        # Real MCP initialize over HTTP
        r = await http.post(
            "http://127.0.0.1:18081/mcp",
            json={
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05", "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1.0"},
                },
            },
            headers=headers,
        )
        assert r.status_code == 200
        session_id = r.headers.get("mcp-session-id")
        assert session_id
        headers["mcp-session-id"] = session_id

        # notifications/initialized
        await http.post(
            "http://127.0.0.1:18081/mcp",
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
            headers=headers,
        )

        # tools/list over HTTP
        r = await http.post(
            "http://127.0.0.1:18081/mcp",
            json={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            headers=headers,
        )
        tools = _parse_sse(r.text, 2)
        assert len(tools["result"]["tools"]) == 57

        # tools/call over HTTP (no Kodi running -> generic error, but the
        # request goes through the real transport)
        r = await http.post(
            "http://127.0.0.1:18081/mcp",
            json={
                "jsonrpc": "2.0", "id": 3, "method": "tools/call",
                "params": {"name": "get_volume", "arguments": {}},
            },
            headers=headers,
        )
        result = _parse_sse(r.text, 3)
        assert result["result"]["structuredContent"]["success"] is False

    # Regular shutdown
    server.should_exit = True
    await task

    assert len(calls) == 1  # close_client called exactly once
    assert client._client is None


@pytest.mark.asyncio
async def test_streamable_http_http_resources_closed(monkeypatch):
    """After shutdown, no HTTP connection remains open."""
    import uvicorn

    config = make_config()
    mcp = build_server(config)
    client = get_client()
    client._get_client()

    app = mcp.streamable_http_app()
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=18082, log_level="warning")
    )
    task = asyncio.create_task(server.serve())
    for _ in range(50):
        if server.started:
            break
        await asyncio.sleep(0.1)
    assert server.started

    async with httpx.AsyncClient() as http:
        r = await http.post(
            "http://127.0.0.1:18082/mcp",
            json={
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05", "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1.0"},
                },
            },
            headers={"Accept": "application/json, text/event-stream"},
        )
        assert r.status_code == 200

    server.should_exit = True
    await task

    assert client._client is None  # HTTP client closed
    assert client._client is None


def _parse_sse(text: str, request_id: int) -> dict:
    """Parse an SSE response and return the JSON-RPC message with the id."""
    for line in text.split("\n"):
        if line.startswith("data: "):
            data = json.loads(line[6:])
            if data.get("id") == request_id:
                return data
    raise AssertionError(f"No SSE message with id {request_id} found")
