"""PVR / live TV tools (group: pvr).

Kodi's own live TV, EPG, timers and recordings. Tools that could collide
with those of other TV servers carry the prefix kodi_pvr_.
"""

import asyncio
from typing import Annotated

from pydantic import Field

from mcp_kodi.client import KodiClient
from mcp_kodi.errors import KodiError, UserError
from mcp_kodi.helpers import clamp_limit, get_active_player, now_for, to_dt
from mcp_kodi.models import GenericResponse, TvSection, ok
from mcp_kodi.registry import kodi_tool


def _slim_broadcast(b: dict, channel_id: int | None = None, with_plot: bool = False) -> dict:
    out: dict = {
        "broadcast_id": b.get("broadcastid"),
        "title": b.get("title"),
        "start": b.get("starttime"),
        "end": b.get("endtime"),
    }
    if channel_id is not None:
        out["channel_id"] = channel_id
    if b.get("episodename"):
        out["episode"] = b["episodename"]
    if with_plot and b.get("plot"):
        out["plot"] = b["plot"][:300]
    if b.get("hastimer"):
        out["has_timer"] = True
    return out


_BROADCAST_PROPS = ["title", "plot", "starttime", "endtime", "episodename", "hastimer"]


def register(mcp, client: KodiClient) -> None:
    """Register the PVR tools."""

    @kodi_tool(mcp, "pvr")
    async def open_tv_section(
        section: Annotated[
            TvSection,
            Field(
                description="tvguide = program guide, tvrecordings = recordings, tvchannels = TV channels, radiochannels = radio stations"
            ),
        ],
    ) -> GenericResponse:
        """Opens a live TV section of Kodi on screen (program guide, recordings, TV channels, radio stations). Starts nothing."""
        await client.send("GUI.ActivateWindow", {"window": section.value})
        return ok(f"Section '{section.value}' opened.")

    @kodi_tool(mcp, "pvr")
    async def get_current_channel_with_name() -> GenericResponse:
        """Returns the TV channel currently playing in Kodi with name, number and channel_id."""
        player = await get_active_player(client, "video")
        item = (
            (
                await client.send(
                    "Player.GetItem",
                    {
                        "playerid": player["playerid"],
                        "properties": ["title", "channel", "channelnumber"],
                    },
                )
            )
            .get("result", {})
            .get("item", {})
        )
        if item.get("type") != "channel":
            return ok("No Kodi TV channel is playing right now.", {"channel": None})

        channel_id = item.get("channelid", item.get("id", -1))
        name = item.get("channel") or item.get("title") or item.get("label") or "Unknown"
        number = item.get("channelnumber")
        if channel_id and int(channel_id) > 0 and not number:
            d = (
                (
                    await client.send(
                        "PVR.GetChannelDetails",
                        {
                            "channelid": int(channel_id),
                            "properties": ["channel", "channelnumber"],
                        },
                    )
                )
                .get("result", {})
                .get("channeldetails", {})
            )
            number = d.get("channelnumber")
        return ok(
            f"Current channel: {name} (channel_id {channel_id}, number {number}).",
            {"channel": {"channel_id": channel_id, "name": name, "number": number}},
        )

    @kodi_tool(mcp, "pvr")
    async def get_channels(
        query: Annotated[str, Field(description="Optional: part of the channel name as a filter, e.g. 'BBC'")] = "",
        channel_group_id: Annotated[
            str, Field(description="'alltv' (default), 'allradio' or a group ID from get_channel_groups")
        ] = "alltv",
        limit: Annotated[int, Field(description="Maximum number of results (default 50, at most 200)")] = 50,
    ) -> GenericResponse:
        """Lists Kodi TV channels with channel_id, number, name and the current program. Switch with kodi_pvr_switch_channel(channel_id)."""
        gid = int(channel_group_id) if channel_group_id.strip().isdigit() else channel_group_id.strip()
        res = await client.send(
            "PVR.GetChannels",
            {
                "channelgroupid": gid,
                "properties": ["channel", "channelnumber", "broadcastnow"],
            },
        )
        channels = res.get("result", {}).get("channels", [])
        if query.strip():
            needle = query.strip().casefold()
            channels = [c for c in channels if needle in (c.get("channel") or c.get("label") or "").casefold()]
        total = len(channels)
        slim = [
            {
                "channel_id": c.get("channelid"),
                "number": c.get("channelnumber"),
                "name": c.get("channel") or c.get("label"),
                "now": (c.get("broadcastnow") or {}).get("title"),
            }
            for c in channels[: clamp_limit(limit, 50, 200)]
        ]
        return ok(f"{total} channel(s) found, {len(slim)} listed.", {"channels": slim, "total": total})

    @kodi_tool(mcp, "pvr")
    async def get_channel_groups(
        channel_type: Annotated[str, Field(description="'tv' (default) or 'radio'")] = "tv",
    ) -> GenericResponse:
        """Lists the channel groups (e.g. favorites) with their ID for get_channels."""
        res = await client.send("PVR.GetChannelGroups", {"channeltype": channel_type})
        groups = [
            {"group_id": g.get("channelgroupid"), "name": g.get("label")}
            for g in res.get("result", {}).get("channelgroups", [])
        ]
        return ok(f"{len(groups)} channel group(s) found.", {"groups": groups})

    @kodi_tool(mcp, "pvr")
    async def get_channel_details(
        channel_id: Annotated[int, Field(description="channel_id from get_channels")],
    ) -> GenericResponse:
        """Returns details of a channel (name, number, locked, current and next program)."""
        res = await client.send(
            "PVR.GetChannelDetails",
            {
                "channelid": channel_id,
                "properties": ["channel", "channelnumber", "locked", "hidden", "broadcastnow", "broadcastnext"],
            },
        )
        d = res.get("result", {}).get("channeldetails", {})
        data = {
            "channel_id": channel_id,
            "name": d.get("channel") or d.get("label"),
            "number": d.get("channelnumber"),
            "locked": d.get("locked"),
            "now": (d.get("broadcastnow") or {}).get("title"),
            "next": (d.get("broadcastnext") or {}).get("title"),
        }
        return ok("Retrieved channel details.", data)

    @kodi_tool(mcp, "pvr")
    async def kodi_pvr_switch_channel(
        channel_id: Annotated[int, Field(description="channel_id from get_channels")],
    ) -> GenericResponse:
        """Switches Kodi to a TV channel (Kodi PVR, not an external TV box)."""
        await client.send("Player.Open", {"item": {"channelid": channel_id}})
        return ok(f"Channel {channel_id} is playing.")

    @kodi_tool(mcp, "pvr")
    async def search_epg_by_title(
        query: Annotated[
            str, Field(description="Search term for the title, episode title or description of a program")
        ],
        channel_id: Annotated[
            int, Field(description="Optional: search only this channel. 0 = all channels (slow)")
        ] = 0,
    ) -> GenericResponse:
        """Searches the program guide for broadcasts. Returns broadcast_id, channel_id, title, start and end (at most 50). Record with add_timer(broadcast_id)."""
        needle = query.strip().lower()
        if not needle:
            raise UserError("Please provide a search term.")

        def matches(b: dict) -> bool:
            return any(needle in (b.get(k) or "").lower() for k in ("title", "plot", "episodename"))

        sem = asyncio.Semaphore(6)

        async def per_channel(ch_id: int) -> list[dict]:
            async with sem:
                try:
                    res = await client.send("PVR.GetBroadcasts", {"channelid": ch_id, "properties": _BROADCAST_PROPS})
                except KodiError:
                    return []
            return [_slim_broadcast(b, ch_id) for b in res.get("result", {}).get("broadcasts", []) if matches(b)]

        if channel_id > 0:
            channel_ids = [channel_id]
        else:
            chans = await client.send("PVR.GetChannels", {"channelgroupid": "alltv", "properties": ["channel"]})
            channel_ids = [
                c["channelid"] for c in chans.get("result", {}).get("channels", []) if c.get("channelid", 0) > 0
            ]

        found = [b for part in await asyncio.gather(*(per_channel(c) for c in channel_ids)) for b in part]
        return ok(
            f"{len(found)} broadcast(s) found for '{query.strip()}'.", {"broadcasts": found[:50], "total": len(found)}
        )

    @kodi_tool(mcp, "pvr")
    async def get_current_and_next_broadcast(
        channel_id: Annotated[int, Field(description="channel_id from get_channels")],
    ) -> GenericResponse:
        """Shows the current and the next broadcast on a channel."""
        res = await client.send("PVR.GetBroadcasts", {"channelid": channel_id, "properties": _BROADCAST_PROPS})
        current = nxt = None
        for b in res.get("result", {}).get("broadcasts", []):
            start, end = to_dt(b.get("starttime")), to_dt(b.get("endtime"))
            if not start or not end:
                continue
            now = now_for(start)
            if start <= now <= end:
                current = b
            elif nxt is None and now < start:
                nxt = b
        if not current and not nxt:
            return ok(f"No broadcasts found on channel {channel_id}.", {"current": None, "next": None})
        return ok(
            f"Now: {current.get('title') if current else 'no broadcast'}; next: {nxt.get('title') if nxt else 'no broadcast'}.",
            {
                "channel_id": channel_id,
                "current": _slim_broadcast(current, with_plot=True) if current else None,
                "next": _slim_broadcast(nxt, with_plot=True) if nxt else None,
            },
        )

    @kodi_tool(mcp, "pvr")
    async def get_broadcasts(
        channel_id: Annotated[int, Field(description="channel_id from get_channels")],
        limit: Annotated[int, Field(description="Maximum number of upcoming broadcasts (default 15, at most 50)")] = 15,
    ) -> GenericResponse:
        """Lists the current and upcoming broadcasts of a channel."""
        res = await client.send("PVR.GetBroadcasts", {"channelid": channel_id, "properties": _BROADCAST_PROPS})
        upcoming = []
        for b in res.get("result", {}).get("broadcasts", []):
            end = to_dt(b.get("endtime"))
            if end and end >= now_for(end):
                upcoming.append(b)
        slim = [_slim_broadcast(b, channel_id) for b in upcoming[: clamp_limit(limit, 15, 50)]]
        return ok(f"{len(slim)} upcoming broadcast(s) on channel {channel_id}.", {"broadcasts": slim})

    @kodi_tool(mcp, "pvr")
    async def get_broadcast_details(
        broadcast_id: Annotated[int, Field(description="broadcast_id from an EPG query")],
    ) -> GenericResponse:
        """Returns details of a broadcast (title, time, genre, description)."""
        res = await client.send(
            "PVR.GetBroadcastDetails",
            {
                "broadcastid": broadcast_id,
                "properties": ["title", "plot", "starttime", "endtime", "genre", "episodename", "hastimer"],
            },
        )
        d = res.get("result", {}).get("broadcastdetails", {})
        data = _slim_broadcast({**d, "broadcastid": broadcast_id}, with_plot=True)
        data["genre"] = d.get("genre", [])
        return ok("Retrieved broadcast details.", data)

    @kodi_tool(mcp, "pvr")
    async def get_pvr_clients() -> GenericResponse:
        """Lists the enabled PVR clients (backends) of Kodi."""
        res = await client.send("PVR.GetClients", {})
        clients = res.get("result", {}).get("pvrclients", [])
        return ok(f"{len(clients)} PVR client(s) found.", {"clients": clients})

    @kodi_tool(mcp, "pvr")
    async def get_timers() -> GenericResponse:
        """Lists all Kodi PVR timers (recordings, reminders, timer rules)."""
        res = await client.send(
            "PVR.GetTimers",
            {
                "properties": ["title", "channelid", "starttime", "endtime", "state", "isradio", "istimerrule"],
            },
        )
        timers = [
            {
                "timer_id": t.get("timerid"),
                "title": t.get("title"),
                "channel_id": t.get("channelid"),
                "start": t.get("starttime"),
                "end": t.get("endtime"),
                "state": t.get("state"),
                "is_rule": t.get("istimerrule"),
            }
            for t in res.get("result", {}).get("timers", [])
        ]
        return ok(f"{len(timers)} timer(s) found.", {"timers": timers})

    @kodi_tool(mcp, "pvr")
    async def add_timer(
        broadcast_id: Annotated[int, Field(description="broadcast_id of the program, e.g. from search_epg_by_title")],
        timer_rule: Annotated[bool, Field(description="True = series timer for all episodes")] = False,
        reminder: Annotated[bool, Field(description="True = reminder only instead of a recording")] = False,
    ) -> GenericResponse:
        """Creates a recording or reminder timer for a broadcast."""
        await client.send("PVR.AddTimer", {"broadcastid": broadcast_id, "timerrule": timer_rule, "reminder": reminder})
        return ok("Timer created.")

    @kodi_tool(mcp, "pvr")
    async def kodi_pvr_delete_timer(
        timer_id: Annotated[int, Field(description="timer_id from get_timers")],
    ) -> GenericResponse:
        """Deletes a Kodi PVR timer (not a timer of an external TV box)."""
        await client.send("PVR.DeleteTimer", {"timerid": timer_id})
        return ok("Timer deleted.")

    @kodi_tool(mcp, "pvr")
    async def toggle_timer(
        broadcast_id: Annotated[int, Field(description="broadcast_id of the program")],
        timer_rule: Annotated[bool, Field(description="True = series timer")] = False,
    ) -> GenericResponse:
        """Creates a timer for a broadcast if none exists, otherwise deletes it."""
        await client.send("PVR.ToggleTimer", {"broadcastid": broadcast_id, "timerrule": timer_rule})
        return ok("Timer toggled.")

    @kodi_tool(mcp, "pvr")
    async def get_recordings() -> GenericResponse:
        """Lists all recordings with recording_id, title, channel, start and watched."""
        res = await client.send(
            "PVR.GetRecordings",
            {
                "properties": ["title", "channel", "starttime", "endtime", "runtime", "playcount"],
            },
        )
        recs = [
            {
                "recording_id": r.get("recordingid"),
                "title": r.get("title"),
                "channel": r.get("channel"),
                "start": r.get("starttime"),
                "watched": (r.get("playcount") or 0) > 0,
            }
            for r in res.get("result", {}).get("recordings", [])
        ]
        return ok(f"{len(recs)} recording(s) found.", {"recordings": recs})

    @kodi_tool(mcp, "pvr")
    async def get_recording_details(
        recording_id: Annotated[int, Field(description="recording_id from get_recordings")],
    ) -> GenericResponse:
        """Returns details of a recording (title, channel, time, description)."""
        res = await client.send(
            "PVR.GetRecordingDetails",
            {
                "recordingid": recording_id,
                "properties": ["title", "runtime", "starttime", "endtime", "channel", "plot"],
            },
        )
        d = res.get("result", {}).get("recordingdetails", {})
        data = {
            "recording_id": recording_id,
            "title": d.get("title"),
            "channel": d.get("channel"),
            "start": d.get("starttime"),
            "end": d.get("endtime"),
            "plot": (d.get("plot") or "")[:600],
        }
        return ok("Retrieved recording details.", data)

    @kodi_tool(mcp, "pvr")
    async def toggle_recording(
        record: Annotated[bool, Field(description="True = start recording, False = stop")] = True,
        channel: Annotated[str, Field(description="'current' (default) or a channel_id as a number")] = "current",
    ) -> GenericResponse:
        """Starts or stops an instant recording on the current or a specific channel."""
        channel_value = int(channel) if str(channel).isdigit() else "current"
        await client.send("PVR.Record", {"record": record, "channel": channel_value})
        return ok("Recording started." if record else "Recording stopped.")

    @kodi_tool(mcp, "pvr")
    async def scan_channels(
        client_id: Annotated[int, Field(description="PVR client ID from get_pvr_clients, -1 = all")] = -1,
    ) -> GenericResponse:
        """Starts a channel scan on one or all PVR clients."""
        await client.send("PVR.Scan", {"clientid": client_id})
        return ok("Channel scan started.")
