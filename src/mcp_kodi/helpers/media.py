"""Shared helper functions for formatting, validation and media access."""

import asyncio
from datetime import datetime

from mcp_kodi.client import KodiClient
from mcp_kodi.errors import UserError
from mcp_kodi.models import GenericResponse, PlaybackAction, ok

SEEK_TOLERANCE = 8  # seconds: Kodi seeks to keyframes


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------


def hms(t: dict) -> int:
    """Convert a Kodi time dict to seconds."""
    return t["hours"] * 3600 + t["minutes"] * 60 + t["seconds"]


def fmt(seconds: int) -> str:
    """Format seconds as HH:MM:SS."""
    return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"


def norm(s: str | None) -> str:
    """Comparison form of a title: lower case, letters and digits only."""
    return "".join(ch for ch in (s or "").casefold() if ch.isalnum())


def as_list(value: object) -> list:
    """Wrap a value in a list; None becomes an empty list."""
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def clamp_limit(limit: int, default: int = 10, maximum: int = 25) -> int:
    """Clamp a limit value into [1, maximum], falling back to default."""
    try:
        return max(1, min(int(limit), maximum))
    except (TypeError, ValueError):
        return default


def rule(field: str, operator: str, value: str) -> dict:
    """Build a Kodi filter rule."""
    return {"field": field, "operator": operator, "value": value}


def build_filter(rules: list[dict]) -> dict | None:
    """Combine filter rules into a Kodi filter object."""
    if not rules:
        return None
    return rules[0] if len(rules) == 1 else {"and": rules}


def to_dt(value: object) -> datetime | None:
    """Parse an ISO timestamp, returning None on failure."""
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def now_for(dt: datetime) -> datetime:
    """Current time in the timezone of dt (or naive local time)."""
    return datetime.now(dt.tzinfo) if dt.tzinfo else datetime.now()


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def stream_value(value: str, extra: tuple[str, ...] = ()) -> int | str:
    """Validate a stream/subtitle selector: an index or 'next'/'previous' (+extra)."""
    v = str(value).strip().lower()
    if v.lstrip("-").isdigit():
        return int(v)
    if v in ("next", "previous") + extra:
        return v
    allowed = ", ".join(f"'{x}'" for x in ("next", "previous") + extra)
    raise UserError(f"Invalid value '{value}'. Allowed: an index (number) or {allowed}.")


# ---------------------------------------------------------------------------
# Media / player access
# ---------------------------------------------------------------------------


async def get_active_player(client: KodiClient, kind: str | None = None) -> dict:
    """Return the active player ('video', 'audio' or any). Raises UserError if nothing is playing."""
    res = await client.send("Player.GetActivePlayers")
    for player in res.get("result") or []:
        if kind is None or player.get("type") == kind:
            return player
    raise UserError(
        {
            "video": "No video is currently playing.",
            "audio": "No music is currently playing.",
        }.get(kind, "Nothing is currently playing.")
    )


async def read_position(client: KodiClient, playerid: int) -> tuple[int, int]:
    """Current position and total length in seconds, read fresh from Kodi."""
    props = await client.send("Player.GetProperties", {"playerid": playerid, "properties": ["time", "totaltime"]})
    return hms(props["result"]["time"]), hms(props["result"]["totaltime"])


async def wait_for_position(client: KodiClient, playerid: int, target: int, attempts: int = 3) -> int:
    """Read the position up to `attempts` times, one second apart, until it is close to the target."""
    position = target
    for _ in range(attempts):
        await asyncio.sleep(1.0)
        position, _total = await read_position(client, playerid)
        if abs(position - target) <= SEEK_TOLERANCE:
            break
    return position


async def playback_action(client: KodiClient, playerid: int, action: PlaybackAction) -> GenericResponse:
    """Execute a playback action (play/pause, stop, next, previous) on a player."""
    match action:
        case PlaybackAction.PLAY_PAUSE:
            res = await client.send("Player.PlayPause", {"playerid": playerid})
            paused = (res.get("result") or {}).get("speed", 1) == 0
            return ok("Paused." if paused else "Playing.", {"paused": paused})
        case PlaybackAction.STOP:
            await client.send("Player.Stop", {"playerid": playerid})
            return ok("Playback stopped.")
        case PlaybackAction.NEXT:
            await client.send("Player.GoTo", {"playerid": playerid, "to": "next"})
            return ok("Skipped to the next item.")
        case PlaybackAction.PREVIOUS:
            await client.send("Player.GoTo", {"playerid": playerid, "to": "previous"})
            return ok("Skipped to the previous item.")
