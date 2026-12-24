"""Tool modules. Importing this package registers all tools on a server."""

from mcp_kodi.tools import composite, movies, music, navigation, pvr, tvshows, volume

# All tool groups; the group is documentation only and does not control
# registration. Every tool is registered via the MCP standard mechanism.
TOOL_MODULES = [
    navigation,  # core: navigation, playback, streams, status, notifications
    movies,  # core: movie search and playback
    tvshows,  # core: TV show search and playback
    volume,  # volume: Kodi's own volume
    music,  # music: Kodi music playback
    pvr,  # pvr: live TV, EPG, timers, recordings
    composite,  # composite tools for common single-call intents
]


def register_all(mcp, client) -> int:
    """Register every tool module on the server. Returns the number of modules."""
    for module in TOOL_MODULES:
        module.register(mcp, client)
    return len(TOOL_MODULES)
