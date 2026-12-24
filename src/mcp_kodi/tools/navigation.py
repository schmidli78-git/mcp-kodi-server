"""Navigation and playback tools (group: core)."""

from typing import Annotated

from pydantic import Field

from mcp_kodi.client import KodiClient
from mcp_kodi.errors import UserError
from mcp_kodi.helpers import (
    SEEK_TOLERANCE,
    fmt,
    get_active_player,
    playback_action,
    read_position,
    stream_value,
    wait_for_position,
)
from mcp_kodi.models import GenericResponse, InputCommand, LibrarySection, PlaybackAction, ok
from mcp_kodi.registry import kodi_tool

_INPUT_RPC: dict[InputCommand, tuple[str, dict | None]] = {
    InputCommand.UP: ("Input.Up", None),
    InputCommand.DOWN: ("Input.Down", None),
    InputCommand.LEFT: ("Input.Left", None),
    InputCommand.RIGHT: ("Input.Right", None),
    InputCommand.SELECT: ("Input.Select", None),
    InputCommand.BACK: ("Input.Back", None),
    InputCommand.HOME: ("Input.Home", None),
    InputCommand.INFO: ("Input.Info", None),
    InputCommand.CONTEXT_MENU: ("Input.ContextMenu", None),
    InputCommand.PAGE_UP: ("Input.ExecuteAction", {"action": "pageup"}),
    InputCommand.PAGE_DOWN: ("Input.ExecuteAction", {"action": "pagedown"}),
    InputCommand.ASPECT_RATIO: ("Input.ExecuteAction", {"action": "aspectratio"}),
    InputCommand.TOGGLE_FULLSCREEN: ("Input.ExecuteAction", {"action": "togglefullscreen"}),
}


def register(mcp, client: KodiClient) -> None:
    """Register the navigation and playback tools."""

    @kodi_tool(mcp, "core")
    async def send_input_command(
        command: Annotated[InputCommand, Field(description="Navigation command")],
    ) -> GenericResponse:
        """Navigates the Kodi menus (up, down, left, right, select, back, home, info, contextmenu, pageup, pagedown) or toggles aspect ratio / fullscreen. NOT for controlling playback: use control_player, seek_relative or set_playback_speed instead."""
        method, params = _INPUT_RPC[command]
        await client.send(method, params)
        return ok(f"Input '{command.value}' sent.")

    @kodi_tool(mcp, "core")
    async def control_player(
        action: Annotated[
            PlaybackAction,
            Field(
                description="play_pause = pause or resume, stop = stop playback, next = next episode / next item in the queue, previous = previous item"
            ),
        ],
    ) -> GenericResponse:
        """Controls the running video: pause/resume, stop, next or previous item. For fast-forward/rewind use seek_relative (jump by a time span) or set_playback_speed (fixed speed). For music playing in Kodi use control_music_player."""
        player = await get_active_player(client, "video")
        return await playback_action(client, player["playerid"], action)

    @kodi_tool(mcp, "core")
    async def set_playback_speed(
        speed: Annotated[
            int, Field(description="Playback speed: 1 (normal), 2, 4, 8, 16 or 32. Negative values rewind (e.g. -4).")
        ],
    ) -> GenericResponse:
        """Sets the playback speed of the running video to a fixed value (fast-forward or rewind). To jump by a specific amount of time use seek_relative instead."""
        if speed not in (-32, -16, -8, -4, -2, 1, 2, 4, 8, 16, 32):
            raise UserError("Allowed values: 1, 2, 4, 8, 16, 32 and the negative values -2, -4, -8, -16, -32.")
        player = await get_active_player(client, "video")
        res = await client.send("Player.SetSpeed", {"playerid": player["playerid"], "speed": speed})
        actual = (res.get("result") or {}).get("speed", speed)
        return ok(f"Playback speed: {actual}x.", {"speed": actual})

    @kodi_tool(mcp, "core")
    async def seek_relative(
        seconds: Annotated[
            int,
            Field(
                description="Seconds relative to the current position. Positive = forward, negative = back (600 = 10 minutes forward, -30 = 30 seconds back)."
            ),
        ],
    ) -> GenericResponse:
        """Jumps forward or back by a time span in the running video and verifies that the jump arrived."""
        from mcp_kodi.models import fail

        player = await get_active_player(client)
        playerid = player["playerid"]

        # Read current position and total length, clamp the target (not before 0, not past the end)
        start, total = await read_position(client, playerid)
        target = max(0, min(total - 5, start + seconds))
        time_value = {
            "hours": target // 3600,
            "minutes": (target % 3600) // 60,
            "seconds": target % 60,
            "milliseconds": 0,
        }

        # According to Kodi's schema (Player.Seek) only {"time": ...}, {"seconds": ...}, {"step": ...} and
        # {"percentage": ...} are valid. Try the absolute time first, then relative seconds.
        # The relative form is not repeatable (applied twice it jumps twice), so it is only tried
        # if the position has not moved so far.
        last_message = "no attempt possible"
        position = start
        for name, value in (("as time", {"time": time_value}), ("relative", {"seconds": seconds})):
            if name == "relative" and abs(position - start) > SEEK_TOLERANCE:
                break
            try:
                await client.send("Player.Seek", {"playerid": playerid, "value": value})
            except Exception as e:  # Kodi rejected this form, try the next one
                last_message = f"Kodi rejected the form '{name}': {e}"
                continue
            position = await wait_for_position(client, playerid, target)
            if abs(position - target) <= SEEK_TOLERANCE:
                return ok(f"Jumped to {fmt(position)}.", {"position_seconds": position})
            last_message = f"After the jump (form '{name}') Kodi is at {fmt(position)}, expected {fmt(target)}"
        return fail(f"The jump did not arrive: {last_message}")

    @kodi_tool(mcp, "core")
    async def show_player_fullscreen() -> GenericResponse:
        """Brings the running playback (video or music) to the foreground and hides the menu."""
        player = await get_active_player(client)
        window = "fullscreenvideo" if player.get("type") == "video" else "visualisation"
        await client.send("GUI.ActivateWindow", {"window": window})
        return ok("Playback is now in the foreground.")

    @kodi_tool(mcp, "core")
    async def open_library(
        section: Annotated[LibrarySection, Field(description="movies = movie library, tvshows = TV show library")],
    ) -> GenericResponse:
        """Opens the movie or TV show library on screen. Starts nothing and returns no titles (use search_movie or search_tvshow for that)."""
        page = "MovieTitles" if section == LibrarySection.MOVIES else "TvShowTitles"
        await client.send("GUI.ActivateWindow", {"window": "videos", "parameters": [page]})
        return ok("Movie library opened." if section == LibrarySection.MOVIES else "TV show library opened.")

    @kodi_tool(mcp, "core")
    async def get_audio_and_subtitle_streams() -> GenericResponse:
        """Lists the audio tracks and subtitles of the running video with index, language and name, and marks the active ones. Call this before set_audio_stream or set_subtitle when the index is unknown."""
        player = await get_active_player(client, "video")
        res = await client.send(
            "Player.GetProperties",
            {
                "playerid": player["playerid"],
                "properties": ["audiostreams", "currentaudiostream", "subtitles", "currentsubtitle", "subtitleenabled"],
            },
        )
        r = res.get("result", {})
        cur_audio = (r.get("currentaudiostream") or {}).get("index")
        cur_sub = (r.get("currentsubtitle") or {}).get("index")
        sub_on = bool(r.get("subtitleenabled"))
        audio = [
            {
                "index": s.get("index"),
                "language": s.get("language"),
                "name": s.get("name"),
                "codec": s.get("codec"),
                "channels": s.get("channels"),
                "active": s.get("index") == cur_audio,
            }
            for s in r.get("audiostreams", [])
        ]
        subs = [
            {
                "index": s.get("index"),
                "language": s.get("language"),
                "name": s.get("name"),
                "active": sub_on and s.get("index") == cur_sub,
            }
            for s in r.get("subtitles", [])
        ]
        return ok(
            f"{len(audio)} audio track(s), {len(subs)} subtitle(s); subtitles are {'on' if sub_on else 'off'}.",
            {"audio_streams": audio, "subtitles": subs, "subtitles_enabled": sub_on},
        )

    @kodi_tool(mcp, "core")
    async def set_audio_stream(
        stream: Annotated[
            str,
            Field(description="Index of the audio track (from get_audio_and_subtitle_streams) or 'next' / 'previous'."),
        ],
    ) -> GenericResponse:
        """Switches the audio track of the running video."""
        player = await get_active_player(client, "video")
        value = stream_value(stream)
        await client.send("Player.SetAudioStream", {"playerid": player["playerid"], "stream": value})
        return ok(f"Audio track switched: {value}.")

    @kodi_tool(mcp, "core")
    async def set_subtitle(
        subtitle: Annotated[
            str,
            Field(
                description="'on', 'off', 'next', 'previous' or the subtitle index (from get_audio_and_subtitle_streams)."
            ),
        ],
    ) -> GenericResponse:
        """Turns subtitles of the running video on or off, or switches the subtitle track."""
        player = await get_active_player(client, "video")
        value = stream_value(subtitle, extra=("on", "off"))
        params: dict = {"playerid": player["playerid"], "subtitle": value}
        if value != "off":
            params["enable"] = True
        await client.send("Player.SetSubtitle", params)
        return ok(f"Subtitles: {value}.")

    @kodi_tool(mcp, "core")
    async def get_current_playback() -> GenericResponse:
        """Reports what is playing right now (video or music): title, type, progress, remaining minutes, paused yes/no, and for videos the first five cast names and a short plot."""
        from mcp_kodi.helpers import as_list, hms

        res = await client.send("Player.GetActivePlayers")
        players = res.get("result") or []
        if not players:
            return ok("Nothing is playing right now.", {"playing": False})

        playerid = players[0]["playerid"]
        props = (
            await client.send(
                "Player.GetProperties",
                {
                    "playerid": playerid,
                    "properties": ["speed", "percentage", "time", "totaltime"],
                },
            )
        )["result"]
        item = (
            await client.send(
                "Player.GetItem",
                {
                    "playerid": playerid,
                    "properties": [
                        "title",
                        "season",
                        "episode",
                        "showtitle",
                        "year",
                        "cast",
                        "plot",
                        "artist",
                        "album",
                    ],
                },
            )
        )["result"]["item"]

        media_type = item.get("type", "unknown")
        title = item.get("title") or item.get("label") or "Unknown"
        show = item.get("showtitle", "")
        if media_type == "unknown" and show:
            media_type = "episode"

        position = hms(props["time"])
        total = hms(props["totaltime"])
        remaining = max(0, total - position)
        paused = props.get("speed", 1) == 0
        artists = ", ".join(str(a) for a in as_list(item.get("artist")))
        cast = [c.get("name", "") for c in item.get("cast", [])[:5]]

        if media_type == "episode":
            name = f"{show} S{int(item.get('season') or 0):02d}E{int(item.get('episode') or 0):02d} '{title}'"
        elif media_type == "song":
            name = f"'{title}'" + (f" by {artists}" if artists else "")
        else:
            name = f"'{title}'" + (f" ({item['year']})" if item.get("year") else "")

        msg = (
            f"Now: {name}, {'paused' if paused else 'playing'}, "
            f"{fmt(position)} of {fmt(total)} ({remaining // 60} min left)."
        )
        return ok(
            msg,
            {
                "playing": True,
                "paused": paused,
                "media_type": media_type,
                "title": title,
                "showtitle": show or None,
                "season": item.get("season") if media_type == "episode" else None,
                "episode": item.get("episode") if media_type == "episode" else None,
                "year": item.get("year") or None,
                "artist": artists or None,
                "album": item.get("album") or None,
                "progress_percent": round(props.get("percentage", 0)),
                "remaining_minutes": remaining // 60,
                "cast": cast,
                "plot": (item.get("plot") or "")[:400],
            },
        )

    @kodi_tool(mcp, "core")
    async def get_next_item() -> GenericResponse:
        """Shows which item comes next in the video queue (e.g. the next episode of a season)."""
        player = await get_active_player(client, "video")
        pos = (
            (
                await client.send(
                    "Player.GetProperties",
                    {
                        "playerid": player["playerid"],
                        "properties": ["position"],
                    },
                )
            )
            .get("result", {})
            .get("position", 0)
        )

        items = (
            (
                await client.send(
                    "Playlist.GetItems",
                    {
                        "playlistid": 1,
                        "properties": ["title", "showtitle", "season", "episode"],
                    },
                )
            )
            .get("result", {})
            .get("items", [])
        )
        if not items:
            return ok("The queue is empty.", {"next_item": None})
        if pos + 1 >= len(items):
            return ok("This is the last item in the queue.", {"next_item": None, "total_queue": len(items)})

        n = items[pos + 1]
        data = {
            "title": n.get("title") or n.get("label"),
            "showtitle": n.get("showtitle") or None,
            "season": n.get("season"),
            "episode": n.get("episode"),
        }
        if n.get("showtitle"):
            msg = f"Up next: {n['showtitle']} season {n.get('season')} episode {n.get('episode')} '{n.get('title')}'."
        else:
            msg = f"Up next: '{data['title']}'."
        return ok(msg, {"next_item": data, "total_queue": len(items)})

    @kodi_tool(mcp, "core")
    async def show_tv_notification(
        message: Annotated[str, Field(description="Text to show on screen")],
        title: Annotated[str, Field(description="Heading of the notification")] = "Notification",
        display_time: Annotated[int, Field(description="Display time in milliseconds (5000 = 5 seconds)")] = 5000,
        icon: Annotated[str, Field(description="Icon: 'info', 'warning' or 'error'")] = "info",
    ) -> GenericResponse:
        """Shows a text notification on the Kodi screen (e.g. a reminder or timer message)."""
        if icon not in ("info", "warning", "error"):
            icon = "info"
        await client.send(
            "GUI.ShowNotification",
            {
                "title": title,
                "message": message,
                "displaytime": max(1500, display_time),
                "image": icon,
            },
        )
        return ok(f"Notification '{title}' shown.")

    @kodi_tool(mcp, "core")
    async def scan_video_library() -> GenericResponse:
        """Starts the Kodi scan that adds new movies and TV shows from disk to the library."""
        await client.send("VideoLibrary.Scan")
        return ok("Video library scan started.")
