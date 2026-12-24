"""Tool registration and uniform error handling.

All tools are registered directly via the MCP standard mechanism
(``tools/list``); there is no visibility filtering. The group argument is
kept only for internal organisation and documentation.
"""

import functools
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from mcp.server.mcpserver import MCPServer

from mcp_kodi.errors import UserError
from mcp_kodi.models import GenericResponse

logger = logging.getLogger("KodiMCPServer")


def create_server(lifespan=None) -> MCPServer:
    """Create the MCP server instance.

    ``lifespan`` is an optional async context manager that runs startup and
    shutdown code (used to close the Kodi client on shutdown).
    """
    return MCPServer("Kodi Remote Control Server", lifespan=lifespan)


def kodi_tool(
    mcp: MCPServer, group: str = "core"
) -> Callable[[Callable[..., Awaitable[GenericResponse]]], Callable[..., Awaitable[GenericResponse]]]:
    """Register a function as an MCP tool and handle errors uniformly.

    ``group`` is documentation only; it no longer controls registration.
    Unexpected exceptions are logged in detail but only a generic message
    is returned to the MCP client, so internal details never leak.
    """

    def decorator(fn: Callable[..., Awaitable[GenericResponse]]) -> Callable[..., Awaitable[GenericResponse]]:
        @functools.wraps(fn)
        async def wrapper(*args: Any, **kwargs: Any) -> GenericResponse:
            try:
                return await fn(*args, **kwargs)
            except UserError as e:
                return GenericResponse(success=False, message=str(e))
            except Exception as e:
                logger.error("%s error: %s", fn.__name__, e, exc_info=True)
                return GenericResponse(
                    success=False,
                    message=f"{fn.__name__} failed. Check the server log for details.",
                )

        return mcp.tool()(wrapper)

    return decorator
