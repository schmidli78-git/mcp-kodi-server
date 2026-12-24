"""Tests for the server lifecycle: the Kodi client is closed on shutdown."""

import pytest

from mcp_kodi.client import close_client, init_client
from mcp_kodi.server import build_server
from tests.conftest import make_config


@pytest.mark.asyncio
async def test_client_closed_on_shutdown():
    """The lifespan closes the shared Kodi client when the server shuts down."""
    config = make_config()
    client = init_client(config)
    # Force the underlying HTTP client to exist
    client._get_client()

    from mcp_kodi.server import _lifespan

    async with _lifespan(None):
        assert client._client is not None
    # After the context exits, the client must be closed
    assert client._client is None


@pytest.mark.asyncio
async def test_shutdown_after_error():
    """Shutdown works even if an error occurred inside the lifespan
    (the client is still closed by the context manager exit)."""
    config = make_config()
    client = init_client(config)
    client._get_client()

    from mcp_kodi.server import _lifespan

    with pytest.raises(RuntimeError):
        async with _lifespan(None):
            raise RuntimeError("boom")
    assert client._client is None


@pytest.mark.asyncio
async def test_close_already_closed_client_is_safe():
    """Closing an already closed client does not raise."""
    config = make_config()
    client = init_client(config)
    client._get_client()
    await client.close()
    await close_client()  # must not raise
    assert client._client is None


@pytest.mark.asyncio
async def test_build_server_uses_lifespan():
    """build_server attaches the lifespan to the MCP server."""
    config = make_config()
    mcp = build_server(config)
    assert mcp.settings.lifespan is not None
    await close_client()
