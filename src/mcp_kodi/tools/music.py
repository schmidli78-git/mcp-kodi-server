"""Music tools (group: music)."""

from typing import Annotated

from pydantic import Field

from mcp_kodi.client import KodiClient
from mcp_kodi.helpers import get_active_player, playback_action
from mcp_kodi.models import GenericResponse, PlaybackAction, ok
from mcp_kodi.registry import kodi_tool


def register(mcp, client: KodiClient) -> None:
    """Register the music tools."""

    @kodi_tool(mcp, "music")
    async def control_music_player(
        action: Annotated[PlaybackAction, Field(description="play_pause, stop, next or previous")],
    ) -> GenericResponse:
        """Controls the running music playback in Kodi (pause/resume, stop, next or previous track). Only for music that plays in Kodi itself."""
        player = await get_active_player(client, "audio")
        return await playback_action(client, player["playerid"], action)

    @kodi_tool(mcp, "music")
    async def open_music_library() -> GenericResponse:
        """Opens Kodi's music library on screen. Starts nothing."""
        await client.send("GUI.ActivateWindow", {"window": "music"})
        return ok("Music library opened.")
