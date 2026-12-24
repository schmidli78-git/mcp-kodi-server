"""Composite tools: one call per natural-language intent.

Each tool collapses a common multi-step workflow into a single MCP call.
Ambiguity returns candidates instead of guessing; nothing is started on
ambiguous matches.
"""

import asyncio
from typing import Annotated

from pydantic import Field

from mcp_kodi.client import KodiClient
from mcp_kodi.errors import UserError
from mcp_kodi.helpers import build_filter, norm, rule
from mcp_kodi.models import GenericResponse, fail, ok
from mcp_kodi.registry import kodi_tool
from mcp_kodi.tools.pvr import _BROADCAST_PROPS, _slim_broadcast


def _play_item(item: dict, resume: bool) -> dict:
    """Player.Open params with optional resume, as used by play_movie/play_episode."""
    params: dict = {"item": item}
    if resume:
        params["options"] = {"resume": True}
    return params


async def _find_tvshows_local(client: KodiClient, title: str, limit: int = 10) -> list[dict]:
    """Same local title filtering as search_tvshow (case/space/punctuation insensitive)."""
    res = await client.send(
        "VideoLibrary.GetTVShows",
        {
            "properties": ["title", "year"],
            "sort": {"method": "title", "order": "ascending", "ignorearticle": True},
        },
    )
    shows = res.get("result", {}).get("tvshows", [])
    wanted = norm(title)
    shows = [
        s
        for s in shows
        if wanted in norm(s.get("title")) or (len(norm(s.get("title"))) >= 3 and norm(s.get("title")) in wanted)
    ]
    shows.sort(key=lambda s: norm(s.get("title")) != wanted)
    return shows[:limit]


def _random_rules(genre: str | None, unwatched_only: bool) -> list[dict]:
    rules: list[dict] = []
    if genre:
        rules.append(rule("genre", "contains", genre))
    if unwatched_only:
        rules.append(rule("playcount", "is", "0"))
    return rules


async def _search_epg(client: KodiClient, query: str, channel_id: int) -> list[dict]:
    """Reuse of the search_epg_by_title logic (returns slim broadcasts)."""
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
            except Exception:
                return []
        return [_slim_broadcast(b, ch_id) for b in res.get("result", {}).get("broadcasts", []) if matches(b)]

    if channel_id > 0:
        channel_ids = [channel_id]
    else:
        chans = await client.send("PVR.GetChannels", {"channelgroupid": "alltv", "properties": ["channel"]})
        channel_ids = [c["channelid"] for c in chans.get("result", {}).get("channels", []) if c.get("channelid", 0) > 0]

    found = [b for part in await asyncio.gather(*(per_channel(c) for c in channel_ids)) for b in part]
    return found[:50]


def register(mcp, client: KodiClient) -> None:
    """Register the composite tools."""

    # -----------------------------------------------------------------------
    # Movies
    # -----------------------------------------------------------------------

    @kodi_tool(mcp, "core")
    async def play_movie_by_title(
        title: Annotated[str, Field(description="Movie title or part of it")],
        resume: Annotated[
            bool, Field(description="True (default) = resume if previously stopped; False = from the beginning")
        ] = True,
        unwatched_only: Annotated[bool, Field(description="True = prefer unwatched movies")] = False,
    ) -> GenericResponse:
        """Plays a movie by title in a single call. On an exact title match it starts
        immediately; on multiple matches it returns the candidates so the model can
        pick one and call play_movie(movie_id). Nothing is started on ambiguity."""
        if not title.strip():
            raise UserError("Please provide a movie title.")

        rules: list[dict] = [{"or": [rule("title", "contains", title), rule("originaltitle", "contains", title)]}]
        if unwatched_only:
            rules.append(rule("playcount", "is", "0"))

        res = await client.send(
            "VideoLibrary.GetMovies",
            {
                "properties": ["title", "originaltitle", "year", "playcount"],
                "limits": {"start": 0, "end": 10},
                "sort": {"method": "title", "order": "ascending", "ignorearticle": True},
                "filter": build_filter(rules),
            },
        )
        movies = res.get("result", {}).get("movies", [])
        if not movies:
            return fail(f"No movie matching '{title}' found in the library.")

        wanted = norm(title)
        exact = [m for m in movies if wanted in (norm(m.get("title")), norm(m.get("originaltitle")))]
        if len(exact) == 1:
            await client.send("Player.Open", _play_item({"movieid": exact[0]["movieid"]}, resume))
            return ok(
                f"Playing '{exact[0].get('title')}' ({exact[0].get('year')}).",
                {"started": True, "movie_id": exact[0]["movieid"]},
            )

        # Ambiguous: return candidates, start nothing
        candidates = [
            {
                "movie_id": m["movieid"],
                "title": m.get("title"),
                "year": m.get("year"),
                "watched": m.get("playcount", 0) > 0,
            }
            for m in movies[:10]
        ]
        return fail(
            f"'{title}' matches {len(movies)} movies; nothing started. Pick one and call play_movie(movie_id).",
            {"started": False, "candidates": candidates},
        )

    @kodi_tool(mcp, "core")
    async def play_random_movie(
        genre: Annotated[str | None, Field(description="Optional genre, e.g. Action")] = None,
        unwatched_only: Annotated[bool, Field(description="True (default) = only unwatched movies")] = True,
    ) -> GenericResponse:
        """Picks a random movie and starts it immediately in a single call."""
        res = await client.send(
            "VideoLibrary.GetMovies",
            {
                "properties": ["title", "year", "rating", "runtime"],
                "sort": {"method": "random"},
                "limits": {"start": 0, "end": 1},
                "filter": build_filter(_random_rules(genre, unwatched_only)),
            },
        )
        movies = res.get("result", {}).get("movies", [])
        if not movies:
            return fail("No matching movie found for a random pick.")

        m = movies[0]
        await client.send("Player.Open", {"item": {"movieid": m["movieid"]}})
        return ok(
            f"Playing random pick '{m.get('title')}' ({m.get('year')}).", {"started": True, "movie_id": m["movieid"]}
        )

    # -----------------------------------------------------------------------
    # TV shows and episodes
    # -----------------------------------------------------------------------

    @kodi_tool(mcp, "core")
    async def play_next_episode(
        show_title: Annotated[str, Field(description="TV show title or part of it")],
        season: Annotated[
            int | None, Field(description="Optional season number; default = first unwatched episode overall")
        ] = None,
        resume: Annotated[bool, Field(description="True (default) = resume if previously stopped")] = True,
    ) -> GenericResponse:
        """Plays the next unwatched episode of a TV show in a single call.
        On an ambiguous show title it returns candidates instead of guessing."""
        if not show_title.strip():
            raise UserError("Please provide a TV show title.")

        shows = await _find_tvshows_local(client, show_title, limit=10)
        if not shows:
            return fail(f"No TV show matching '{show_title}' found in the library.")

        wanted = norm(show_title)
        exact = [s for s in shows if norm(s.get("title")) == wanted]
        if len(exact) > 1 or (len(shows) > 1 and not exact):
            candidates = [{"tvshow_id": s["tvshowid"], "title": s.get("title")} for s in shows[:10]]
            return fail(
                f"'{show_title}' matches {len(shows)} shows; nothing started. "
                f"Pick one and call get_continue_watching(tvshow_id).",
                {"started": False, "candidates": candidates},
            )

        show = (exact or shows)[0]
        ep_res = await client.send(
            "VideoLibrary.GetEpisodes",
            {
                "tvshowid": show["tvshowid"],
                "properties": ["title", "season", "episode", "playcount"],
            },
        )
        episodes = sorted(
            (e for e in ep_res.get("result", {}).get("episodes", []) if (e.get("season") or 0) > 0),
            key=lambda e: (e.get("season", 0), e.get("episode", 0)),
        )
        if season is not None:
            episodes = [e for e in episodes if e.get("season") == season]
            if not episodes:
                return fail(f"No episodes found for season {season} of '{show.get('title')}'.")
            nxt = next((e for e in episodes if e.get("playcount", 0) == 0), episodes[0])
        else:
            nxt = next((e for e in episodes if e.get("playcount", 0) == 0), None)
            if not nxt:
                return ok(
                    f"All episodes of '{show.get('title')}' are watched; nothing to continue.", {"started": False}
                )

        await client.send("Player.Open", _play_item({"episodeid": nxt["episodeid"]}, resume))
        return ok(
            f"Playing '{show.get('title')}' S{int(nxt.get('season') or 0):02d}E{int(nxt.get('episode') or 0):02d} '{nxt.get('title')}'.",
            {
                "started": True,
                "episode_id": nxt["episodeid"],
                "season": nxt.get("season"),
                "episode": nxt.get("episode"),
            },
        )

    @kodi_tool(mcp, "core")
    async def play_season_by_title(
        show_title: Annotated[str, Field(description="TV show title or part of it")],
        season: Annotated[int, Field(description="Season number, e.g. 3")],
    ) -> GenericResponse:
        """Plays a complete season of a TV show by title in a single call.
        On an ambiguous show title it returns candidates instead of guessing."""
        if not show_title.strip():
            raise UserError("Please provide a TV show title.")

        shows = await _find_tvshows_local(client, show_title, limit=10)
        if not shows:
            return fail(f"No TV show matching '{show_title}' found in the library.")

        wanted = norm(show_title)
        exact = [s for s in shows if norm(s.get("title")) == wanted]
        if len(exact) > 1 or (len(shows) > 1 and not exact):
            candidates = [{"tvshow_id": s["tvshowid"], "title": s.get("title")} for s in shows[:10]]
            return fail(
                f"'{show_title}' matches {len(shows)} shows; nothing started. "
                f"Pick one and call play_season(tvshow_id, season).",
                {"started": False, "candidates": candidates},
            )

        show = (exact or shows)[0]
        res = await client.send(
            "VideoLibrary.GetEpisodes",
            {
                "tvshowid": show["tvshowid"],
                "season": season,
                "properties": ["episode"],
            },
        )
        episodes = sorted(res.get("result", {}).get("episodes", []), key=lambda e: e.get("episode", 0))
        if not episodes:
            return fail(f"No episodes found for season {season} of '{show.get('title')}'.")

        await client.send("Playlist.Clear", {"playlistid": 1})  # playlist 1 = video
        for ep in episodes:
            await client.send("Playlist.Add", {"playlistid": 1, "item": {"episodeid": ep["episodeid"]}})
        await client.send("Player.Open", {"item": {"playlistid": 1, "position": 0}})
        return ok(
            f"Playing season {season} of '{show.get('title')}', {len(episodes)} episodes queued.",
            {"started": True, "tvshow_id": show["tvshowid"], "season": season, "episodes_queued": len(episodes)},
        )

    @kodi_tool(mcp, "core")
    async def play_episode_by_number(
        show_title: Annotated[str, Field(description="TV show title or part of it")],
        season: Annotated[int, Field(description="Season number")],
        episode: Annotated[int, Field(description="Episode number within the season")],
        resume: Annotated[
            bool, Field(description="True (default) = resume if previously stopped; False = from the beginning")
        ] = True,
    ) -> GenericResponse:
        """Plays one specific episode by show title, season and episode number in a
        single call. Ambiguous titles return candidates instead of guessing."""
        if not show_title.strip():
            raise UserError("Please provide a TV show title.")

        shows = await _find_tvshows_local(client, show_title, limit=10)
        if not shows:
            return fail(f"No TV show matching '{show_title}' found in the library.")

        wanted = norm(show_title)
        exact = [s for s in shows if norm(s.get("title")) == wanted]
        if len(exact) > 1 or (len(shows) > 1 and not exact):
            candidates = [{"tvshow_id": s["tvshowid"], "title": s.get("title")} for s in shows[:10]]
            return fail(
                f"'{show_title}' matches {len(shows)} shows; nothing started. "
                f"Pick one and call get_tvshow_episodes(tvshow_id, season).",
                {"started": False, "candidates": candidates},
            )

        show = (exact or shows)[0]
        res = await client.send(
            "VideoLibrary.GetEpisodes",
            {
                "tvshowid": show["tvshowid"],
                "season": season,
                "properties": ["title", "episode", "season", "playcount"],
            },
        )
        episodes = res.get("result", {}).get("episodes", [])
        match = next((e for e in episodes if e.get("episode") == episode), None)
        if not match:
            return fail(f"No episode {episode} in season {season} of '{show.get('title')}'.")

        await client.send("Player.Open", _play_item({"episodeid": match["episodeid"]}, resume))
        return ok(
            f"Playing '{show.get('title')}' S{season:02d}E{episode:02d} '{match.get('title')}'.",
            {"started": True, "episode_id": match["episodeid"]},
        )

    @kodi_tool(mcp, "core")
    async def play_next_season(
        show_title: Annotated[str, Field(description="TV show title or part of it")],
    ) -> GenericResponse:
        """Plays the first season that contains unwatched episodes (in show order),
        queued as a playlist, in a single call. Returns candidates on ambiguous titles."""
        if not show_title.strip():
            raise UserError("Please provide a TV show title.")

        shows = await _find_tvshows_local(client, show_title, limit=10)
        if not shows:
            return fail(f"No TV show matching '{show_title}' found in the library.")

        wanted = norm(show_title)
        exact = [s for s in shows if norm(s.get("title")) == wanted]
        if len(exact) > 1 or (len(shows) > 1 and not exact):
            candidates = [{"tvshow_id": s["tvshowid"], "title": s.get("title")} for s in shows[:10]]
            return fail(
                f"'{show_title}' matches {len(shows)} shows; nothing started. "
                f"Pick one and call play_season(tvshow_id, season).",
                {"started": False, "candidates": candidates},
            )

        show = (exact or shows)[0]
        seasons_res = await client.send(
            "VideoLibrary.GetSeasons",
            {
                "tvshowid": show["tvshowid"],
                "properties": ["season", "episode"],
            },
        )
        seasons = sorted(
            (s for s in seasons_res.get("result", {}).get("seasons", []) if (s.get("season") or 0) > 0),
            key=lambda s: s.get("season", 0),
        )

        for s in seasons:
            ep_res = await client.send(
                "VideoLibrary.GetEpisodes",
                {
                    "tvshowid": show["tvshowid"],
                    "season": s["season"],
                    "properties": ["episode", "playcount"],
                },
            )
            eps = ep_res.get("result", {}).get("episodes", [])
            if not any(e.get("playcount", 0) == 0 for e in eps):
                continue  # season fully watched, try the next one

            await client.send("Playlist.Clear", {"playlistid": 1})
            for ep in sorted(eps, key=lambda e: e.get("episode", 0)):
                await client.send("Playlist.Add", {"playlistid": 1, "item": {"episodeid": ep["episodeid"]}})
            await client.send("Player.Open", {"item": {"playlistid": 1, "position": 0}})
            return ok(
                f"Playing season {s['season']} of '{show.get('title')}' ({len(eps)} episodes queued).",
                {"started": True, "tvshow_id": show["tvshowid"], "season": s["season"], "episodes_queued": len(eps)},
            )

        return ok(f"All seasons of '{show.get('title')}' are fully watched; nothing to play.", {"started": False})

    # -----------------------------------------------------------------------
    # PVR
    # -----------------------------------------------------------------------

    @kodi_tool(mcp, "pvr")
    async def record_broadcast_by_title(
        query: Annotated[str, Field(description="Program title, episode title or description")],
        reminder: Annotated[bool, Field(description="True = reminder only, False = recording (default)")] = False,
        series: Annotated[bool, Field(description="True = series timer for all episodes")] = False,
        channel_id: Annotated[int, Field(description="Optional: limit search to this channel; 0 = all channels")] = 0,
    ) -> GenericResponse:
        """Searches the EPG and creates the timer in one call. On multiple matches it
        returns the broadcasts so the model can pick one and call add_timer."""
        found = await _search_epg(client, query, channel_id)
        if not found:
            return fail(f"No broadcasts matching '{query}' found.")
        if len(found) > 1:
            return fail(
                f"'{query}' matches {len(found)} broadcasts; no timer created. "
                f"Pick one broadcast_id and call add_timer.",
                {"started": False, "broadcasts": [_slim_broadcast(b) for b in found[:10]]},
            )
        await client.send(
            "PVR.AddTimer",
            {
                "broadcastid": found[0]["broadcast_id"],
                "timerrule": series,
                "reminder": reminder,
            },
        )
        kind = "Reminder" if reminder else "Recording timer"
        return ok(
            f"{kind} created for '{found[0].get('title')}'.",
            {"started": True, "broadcast_id": found[0]["broadcast_id"]},
        )

    @kodi_tool(mcp, "pvr")
    async def play_recording_by_title(
        title: Annotated[str | None, Field(description="Recording title; omit to play the newest recording")] = None,
    ) -> GenericResponse:
        """Starts a PVR recording by title, or the newest one if no title is given.
        On ambiguous titles it returns candidates instead of guessing."""
        res = await client.send(
            "PVR.GetRecordings",
            {
                "properties": ["title", "channel", "starttime", "playcount"],
            },
        )
        recs = res.get("result", {}).get("recordings", [])
        if not recs:
            return fail("No recordings found.")

        if title is None:
            newest = max(recs, key=lambda r: r.get("starttime") or "")
            await client.send("Player.Open", {"item": {"recordingid": newest["recordingid"]}})
            return ok(
                f"Playing newest recording '{newest.get('title')}'.",
                {"started": True, "recording_id": newest["recordingid"]},
            )

        wanted = norm(title)
        matches = [r for r in recs if wanted in norm(r.get("title"))]
        if not matches:
            return fail(f"No recording matching '{title}' found.")
        if len(matches) > 1:
            return fail(
                f"'{title}' matches {len(matches)} recordings; nothing started.",
                {
                    "started": False,
                    "candidates": [{"recording_id": r["recordingid"], "title": r.get("title")} for r in matches[:10]],
                },
            )
        r = matches[0]
        await client.send("Player.Open", {"item": {"recordingid": r["recordingid"]}})
        return ok(f"Playing recording '{r.get('title')}'.", {"started": True, "recording_id": r["recordingid"]})

    @kodi_tool(mcp, "pvr")
    async def zap_to_channel_by_name(
        name: Annotated[str, Field(description="Channel name or part of it, e.g. 'BBC'")],
    ) -> GenericResponse:
        """Switches Kodi to a channel by name in a single call. Exact match wins;
        on multiple matches nothing changes and the candidates are returned."""
        if not name.strip():
            raise UserError("Please provide a channel name.")

        res = await client.send(
            "PVR.GetChannels",
            {
                "channelgroupid": "alltv",
                "properties": ["channel", "channelnumber"],
            },
        )
        channels = res.get("result", {}).get("channels", [])
        needle = name.strip().casefold()
        exact = [c for c in channels if (c.get("channel") or c.get("label") or "").casefold() == needle]
        partial = [c for c in channels if needle in (c.get("channel") or c.get("label") or "").casefold()]
        matches = exact or partial
        if not matches:
            return fail(f"No channel matching '{name}' found.")
        if len(matches) > 1:
            return fail(
                f"'{name}' matches {len(matches)} channels; nothing changed.",
                {
                    "started": False,
                    "candidates": [
                        {"channel_id": c.get("channelid"), "name": c.get("channel") or c.get("label")}
                        for c in matches[:10]
                    ],
                },
            )
        ch = matches[0]
        await client.send("Player.Open", {"item": {"channelid": ch["channelid"]}})
        return ok(
            f"Switched to '{ch.get('channel') or ch.get('label')}'.", {"started": True, "channel_id": ch["channelid"]}
        )
