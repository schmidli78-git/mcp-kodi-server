"""Server entry point: load configuration, register tools, run the MCP server."""

import logging
from contextlib import asynccontextmanager

import click

from mcp_kodi.client import close_client, init_client
from mcp_kodi.config import Config, load_config
from mcp_kodi.logging_setup import setup_logging
from mcp_kodi.registry import create_server
from mcp_kodi.tools import register_all

logger = logging.getLogger("KodiMCPServer")


@asynccontextmanager
async def _lifespan(server):
    """Close the Kodi HTTP client when the server shuts down.

    The close runs in a finally block so the client is also closed when
    the server shuts down because of an error.
    """
    try:
        yield
    finally:
        await close_client()


def build_server(config: Config):
    """Create the MCP server, initialise the Kodi client and register all tools."""
    setup_logging(config)
    client = init_client(config)
    mcp = create_server(lifespan=_lifespan)
    register_all(mcp, client)
    logger.info("Kodi: %s | transport: %s", config.safe_url, config.transport)
    return mcp


@click.command()
@click.option(
    "--transport",
    type=click.Choice(["streamable-http", "stdio"]),
    default=None,
    show_default=True,
    help="MCP transport. Default: KODI_MCP_TRANSPORT or 'streamable-http'.",
)
@click.option(
    "--host",
    default=None,
    show_default=True,
    help="Bind address. Default: KODI_MCP_HOST or '127.0.0.1'. "
    "0.0.0.0 opens the server to the whole network; it has no authentication of its own.",
)
@click.option("--port", type=int, default=None, show_default=True, help="Port. Default: KODI_MCP_PORT or 8080.")
def main(transport: str | None, host: str | None, port: int | None) -> None:
    """Run the Kodi MCP server."""
    config = load_config()
    transport = transport or config.transport
    host = host or config.host
    port = port if port is not None else config.port

    if host == "0.0.0.0":
        logger.warning(
            "Binding to 0.0.0.0 exposes the server to the whole network. "
            "It has no authentication of its own; secure it with a firewall "
            "and trusted networks only."
        )

    mcp = build_server(config)

    if transport == "stdio":
        mcp.run(transport="stdio")
    else:
        logger.info("Streamable HTTP on %s:%d", host, port)
        mcp.run(transport="streamable-http", host=host, port=port)


def run() -> None:
    """Console-script entry point."""
    main()


if __name__ == "__main__":
    main()
