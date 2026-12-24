"""Transport lifecycle integration tests.

These tests prove that ``close_client()`` is actually called when the real
MCP transports (STDIO and Streamable HTTP) shut down the server. They run
the server's actual request loop (``Server.run``) with in-memory streams –
the same loop the STDIO transport uses – and the Streamable HTTP app via
the ASGI lifespan, and record the ``close_client`` calls.
"""

import asyncio

import pytest
from conftest import make_config
from mcp import ClientSession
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


@pytest.mark.asyncio
async def test_stdio_transport_lifespan_closes_client(monkeypatch):
    """The STDIO transport loop (Server.run) enters the lifespan and closes
    the client when the session ends."""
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
        # Session closed -> server loop ends -> lifespan exits
        await asyncio.sleep(0.3)

    assert len(calls) == 1  # close_client called exactly once
    assert client._client is None
    if not server_task.done():
        server_task.cancel()


@pytest.mark.asyncio
async def test_stdio_abrupt_disconnect_closes_client(monkeypatch):
    """The client is closed even when the client disconnects abruptly."""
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
            # Abruptly leave the session context
        await asyncio.sleep(0.3)

    assert len(calls) == 1
    assert client._client is None
    if not server_task.done():
        server_task.cancel()


@pytest.mark.asyncio
async def test_stdio_error_during_operation_closes_client(monkeypatch):
    """A tool error during operation does not prevent the client from being
    closed on shutdown."""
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


@pytest.mark.asyncio
async def test_streamable_http_lifespan_closes_client(monkeypatch):
    """The Streamable HTTP app runs the lifespan via ASGI and closes the
    client when the app shuts down."""
    from starlette.testclient import TestClient

    calls = _record_close_calls(monkeypatch)
    config = make_config()
    mcp = build_server(config)
    client = get_client()
    client._get_client()

    app = mcp.streamable_http_app()
    with TestClient(app):
        assert client._client is not None  # alive while running

    assert len(calls) == 1  # close_client called exactly once
    assert client._client is None


@pytest.mark.asyncio
async def test_streamable_http_error_during_operation_closes_client(monkeypatch):
    """A tool error during operation does not prevent the Streamable HTTP
    client from being closed on shutdown.

    The tool is called directly through the server's request handlers (the
    same path the transport uses), then the app is shut down.
    """
    from starlette.testclient import TestClient

    calls = _record_close_calls(monkeypatch)
    config = make_config()
    mcp = build_server(config)
    client = get_client()
    client._get_client()

    @kodi_tool(mcp, "core")
    async def failing() -> GenericResponse:
        raise RuntimeError("operation error")

    # Call the failing tool through the server's tool manager (the path the
    # transport uses), then shut the app down.
    result = await mcp.call_tool("failing", {})
    assert result.structured_content["success"] is False

    app = mcp.streamable_http_app()
    with TestClient(app):
        pass
    assert len(calls) == 1
    assert client._client is None


@pytest.mark.asyncio
async def test_no_resources_open_after_shutdown(monkeypatch):
    """After shutdown, no HTTP connection remains open."""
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
        await asyncio.sleep(0.3)

    assert client._client is None  # HTTP client closed
    if not server_task.done():
        server_task.cancel()
