"""Integration tests for the server lifecycle across the real transports.

These tests exercise the actual MCP server lifecycle (not just the
_lifespan context manager directly) and verify that the Kodi client is
closed when the server shuts down.
"""

import asyncio
import os
import sys

import pytest
from conftest import make_config

from mcp_kodi.client import close_client, get_client, init_client
from mcp_kodi.server import build_server


@pytest.mark.asyncio
async def test_stdio_subprocess_lifecycle():
    """Run the real server as a stdio subprocess, handshake, and verify
    the server exits cleanly (the lifespan closes the client)."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_kodi", "--transport", "stdio"],
        env={**os.environ, "KODI_MCP_TRANSPORT": "stdio"},
    )
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        await session.initialize()
        tools = await session.list_tools()
        assert len(tools.tools) == 57
    # After the session closes, the server process exits and the lifespan
    # has run (closing the client inside the subprocess).


@pytest.mark.asyncio
async def test_streamable_http_lifespan_closes_client():
    """The streamable-http app runs the lifespan via ASGI; the client is
    closed when the app shuts down."""
    from starlette.testclient import TestClient

    config = make_config()
    mcp = build_server(config)
    client = get_client()
    client._get_client()

    app = mcp.streamable_http_app()
    with TestClient(app):
        assert client._client is not None  # alive while running
    assert client._client is None  # closed after shutdown


@pytest.mark.asyncio
async def test_wrapped_lifespan_closes_client():
    """The lifespan wrapped by MCPServer closes the client build_server
    created (the real framework path, not the raw _lifespan)."""
    config = make_config()
    mcp = build_server(config)
    client = get_client()
    client._get_client()

    lowlevel = mcp._lowlevel_server
    async with lowlevel.lifespan(lowlevel):
        assert client._client is not None
    assert client._client is None


@pytest.mark.asyncio
async def test_parallel_requests_then_close():
    """Concurrent requests work with the shared client, and closing after
    them is safe."""
    import httpx

    config = make_config(retry_count=1, retry_delay=0.0)
    client = init_client(config)

    async def slow_post(request):
        await asyncio.sleep(0.02)
        return httpx.Response(200, json={"result": {}})

    client._client = httpx.AsyncClient(transport=httpx.MockTransport(slow_post))
    results = await asyncio.gather(*[client.send("X") for _ in range(5)])
    assert len(results) == 5
    await close_client()
    assert get_client.__globals__["_client"] is None


@pytest.mark.asyncio
async def test_multiple_close_is_safe():
    """Closing the client several times does not raise."""
    config = make_config()
    client = init_client(config)
    client._get_client()
    await close_client()
    await close_client()
    await close_client()
    assert get_client.__globals__["_client"] is None


@pytest.mark.asyncio
async def test_error_during_runtime_closes_client():
    """The client is closed even when an error occurs during the lifespan
    (the finally block guarantees it)."""
    config = make_config()
    mcp = build_server(config)
    client = get_client()
    client._get_client()

    lowlevel = mcp._lowlevel_server
    with pytest.raises(RuntimeError):
        async with lowlevel.lifespan(lowlevel):
            raise RuntimeError("boom")
    assert client._client is None
