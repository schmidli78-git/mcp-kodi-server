"""Volume tools (group: volume)."""

from typing import Annotated

from pydantic import Field

from mcp_kodi.client import KodiClient
from mcp_kodi.models import GenericResponse, ok
from mcp_kodi.registry import kodi_tool


def register(mcp, client: KodiClient) -> None:
    """Register the volume tools."""

    @kodi_tool(mcp, "volume")
    async def set_volume(
        volume: Annotated[int, Field(description="Volume in percent, 0 to 100.", ge=0, le=100)],
    ) -> GenericResponse:
        """Sets Kodi's volume to a fixed percentage."""
        await client.send("Application.SetVolume", {"volume": volume})
        return ok(f"Volume set to {volume}%.", {"volume": volume})

    @kodi_tool(mcp, "volume")
    async def get_volume() -> GenericResponse:
        """Returns Kodi's volume and mute state."""
        res = await client.send("Application.GetProperties", {"properties": ["volume", "mute"]})
        vol = res["result"].get("volume", 0)
        mute = res["result"].get("mute", False)
        return ok("Kodi is muted." if mute else f"Volume: {vol}%.", {"volume": vol, "muted": mute})

    @kodi_tool(mcp, "volume")
    async def toggle_mute() -> GenericResponse:
        """Toggles Kodi's mute state."""
        res = await client.send("Application.SetMute", {"mute": "toggle"})
        muted = res.get("result")
        if muted is None:
            return ok("Mute toggled.")
        return ok("Kodi is now muted." if muted else "Kodi is no longer muted.", {"muted": bool(muted)})
