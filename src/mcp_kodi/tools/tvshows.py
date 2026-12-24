"""TV show and episode tools (group: core)."""

import asyncio
from typing import Annotated

from pydantic import Field

from mcp_kodi.client import KodiClient
from mcp_kodi.errors import KodiError
from mcp_kodi.helpers import build_filter, clamp_limit, norm, rule
from mcp_kodi.models import GenericResponse, ok
from mcp_kodi.registry import kodi_tool


def register(mcp, client: KodiClient) -> None:
    """Register the TV show tools."""

    @kodi_tool(mcp, "core")
    async def search_tvshow(
        title: Annotated[
            str | None, Field(description="TV show title or part of it. For a title search set ONLY this parameter.")
        ] = None,
        genre: Annotated[str | None, Field(description="Genre, e.g. Drama or Science Fiction")] = None,
        studio: Annotated[str | None, Field(description="Network or studio, e.g. HBO")] = None,
        year: Annotated[int | None, Field(description="Year the show started")] = None,
        min_rating: Annotated[float | None, Field(description="Minimum rating")] = None,
        recently_added: Annotated[bool, Field(description="True = most recently added shows, newest first")] = False,
        limit: Annotated[int, Field(description="Maximum number of results (default 10, at most 25)")] = 10,
    ) -> GenericResponse:
        """Searches TV shows in the library. Returns tvshow_id, title and year for each result; for exactly one result also the number of episodes and unwatched episodes. exact_title_match=true marks the result whose title exactly matches. Continue with get_continue_watching(tvshow_id), get_tvshow_seasons(tvshow_id) or play_season."""
        limit = clamp_limit(limit)
        rules: list[dict] = []
        if studio:
            rules.append(rule("studio", "contains", studio))
        if genre:
            rules.append(rule("genre", "contains", "Sci" if "sci" in genre.lower() else genre))
        if year:
            rules.append(rule("year", "is", str(year)))
        if min_rating:
            rules.append(rule("rating", "greaterthan", str(min_rating)))

        params: dict = {
            "properties": ["title", "year"],
            "sort": (
                {"method": "dateadded", "order": "descending"}
                if recently_added
                else {"method": "title", "order": "ascending", "ignorearticle": True}
            ),
        }
        flt = build_filter(rules)
        if flt:
            params["filter"] = flt

        res = await client.send("VideoLibrary.GetTVShows", params)
        shows = res.get("result", {}).get("tvshows", [])

        # Title filter runs locally: ignores case, spaces and punctuation
        wanted = norm(title) if title else ""
        if wanted:
            shows = [
                s
                for s in shows
                if wanted in norm(s.get("title")) or (len(norm(s.get("title"))) >= 3 and norm(s.get("title")) in wanted)
            ]
            shows.sort(key=lambda s: norm(s.get("title")) != wanted)  # exact matches first

        if not shows:
            return ok("No matching TV show found in the library.", {"tvshows": [], "total": 0})

        total = len(shows)
        out = []
        for s in shows[:limit]:
            item = {"tvshow_id": s["tvshowid"], "title": s.get("title"), "year": s.get("year")}
            if wanted and norm(s.get("title")) == wanted:
                item["exact_title_match"] = True
            out.append(item)

        if total == 1:
            d = (
                (
                    await client.send(
                        "VideoLibrary.GetTVShowDetails",
                        {
                            "tvshowid": out[0]["tvshow_id"],
                            "properties": ["episode", "watchedepisodes"],
                        },
                    )
                )
                .get("result", {})
                .get("tvshowdetails", {})
            )
            episodes = d.get("episode", 0) or 0
            unwatched = max(0, episodes - (d.get("watchedepisodes", 0) or 0))
            out[0]["episodes"] = episodes
            out[0]["unwatched_episodes"] = unwatched
            extra = f" with {unwatched} unwatched episodes" if unwatched else " (fully watched)"
            return ok(f"Found TV show '{out[0]['title']}' ({out[0]['year']}){extra}.", {"tvshows": out, "total": 1})

        return ok(f"{total} TV shows found, {len(out)} listed.", {"tvshows": out, "total": total})

    @kodi_tool(mcp, "core")
    async def search_tvshow_by_actor(
        actor: Annotated[str, Field(description="Name or part of the name of the actor, e.g. Shanks")],
    ) -> GenericResponse:
        """Searches TV shows by the cast of their FIRST episode. Takes a few seconds on a large library and does not find actors who only appear in later episodes. Returns tvshow_id and title."""
        base = await client.send("VideoLibrary.GetTVShows", {"properties": ["title"]})
        all_shows = base.get("result", {}).get("tvshows", [])
        if not all_shows:
            return ok("No TV shows found in the library.", {"tvshows": []})

        needle = actor.lower().strip()
        sem = asyncio.Semaphore(8)  # do not hit Kodi with hundreds of simultaneous requests

        async def check(show: dict) -> dict | None:
            async with sem:
                try:
                    ep = await client.send(
                        "VideoLibrary.GetEpisodes",
                        {
                            "tvshowid": show["tvshowid"],
                            "limits": {"start": 0, "end": 1},
                            "properties": ["cast"],
                        },
                    )
                except KodiError:
                    return None  # skip a broken show
            episodes = ep.get("result", {}).get("episodes", [])
            if episodes and any(needle in m.get("name", "").lower() for m in episodes[0].get("cast", [])):
                return {"tvshow_id": show["tvshowid"], "title": show.get("title")}
            return None

        found = [s for s in await asyncio.gather(*(check(s) for s in all_shows)) if s]
        if not found:
            return ok(f"No TV shows with '{actor}' found.", {"tvshows": []})
        return ok(f"{len(found)} TV show(s) with '{actor}' found.", {"tvshows": found[:25], "total": len(found)})

    @kodi_tool(mcp, "core")
    async def get_tvshow_seasons(
        tvshow_id: Annotated[int, Field(description="tvshow_id from search_tvshow")],
    ) -> GenericResponse:
        """Lists the seasons of a TV show with season number and number of episodes."""
        res = await client.send("VideoLibrary.GetSeasons", {"tvshowid": tvshow_id, "properties": ["season", "episode"]})
        seasons = [
            {"season": s.get("season"), "episodes": s.get("episode")} for s in res.get("result", {}).get("seasons", [])
        ]
        if not seasons:
            return ok("No seasons found for this TV show.", {"seasons": []})
        return ok(f"{len(seasons)} season(s) found.", {"seasons": seasons})

    @kodi_tool(mcp, "core")
    async def get_tvshow_episodes(
        tvshow_id: Annotated[int, Field(description="tvshow_id from search_tvshow")],
        season_number: Annotated[int, Field(description="Season number")],
    ) -> GenericResponse:
        """Lists the episodes of a season with episode_id, episode number, title and watched. Play with play_episode(episode_id)."""
        res = await client.send(
            "VideoLibrary.GetEpisodes",
            {
                "tvshowid": tvshow_id,
                "season": season_number,
                "properties": ["title", "episode", "season", "playcount"],
            },
        )
        episodes = sorted(res.get("result", {}).get("episodes", []), key=lambda e: e.get("episode", 0))
        if not episodes:
            return ok("No episodes found for this season.", {"episodes": []})

        total = len(episodes)
        watched = sum(1 for e in episodes if e.get("playcount", 0) > 0)
        if watched == total:
            msg = f"Season {season_number} has {total} episodes, all already watched."
        elif watched == 0:
            msg = f"Season {season_number} has {total} episodes, none watched yet."
        else:
            msg = f"Season {season_number} has {total} episodes: {watched} watched, {total - watched} remaining."
        slim = [
            {
                "episode_id": e["episodeid"],
                "number": e.get("episode"),
                "title": e.get("title"),
                "watched": e.get("playcount", 0) > 0,
            }
            for e in episodes
        ]
        return ok(msg, {"episodes": slim})

    @kodi_tool(mcp, "core")
    async def play_episode(
        episode_id: Annotated[int, Field(description="episode_id from get_tvshow_episodes or get_continue_watching")],
        resume: Annotated[
            bool,
            Field(
                description="True (default) = resume where the episode was last stopped, if applicable; False = start from the beginning"
            ),
        ] = True,
    ) -> GenericResponse:
        """Plays a single episode on Kodi."""
        params: dict = {"item": {"episodeid": episode_id}}
        if resume:
            params["options"] = {"resume": True}
        await client.send("Player.Open", params)
        return ok(f"Episode (episode_id {episode_id}) started.")

    @kodi_tool(mcp, "core")
    async def play_season(
        tvshow_id: Annotated[int, Field(description="tvshow_id from search_tvshow")],
        season_number: Annotated[int, Field(description="Season number, e.g. 3")],
    ) -> GenericResponse:
        """Plays a complete season (all episodes are queued, playback starts with episode 1)."""
        from mcp_kodi.models import fail

        res = await client.send(
            "VideoLibrary.GetEpisodes",
            {
                "tvshowid": tvshow_id,
                "season": season_number,
                "properties": ["episode"],
            },
        )
        episodes = sorted(res.get("result", {}).get("episodes", []), key=lambda e: e.get("episode", 0))
        if not episodes:
            return fail(f"No episodes found for season {season_number}.")

        await client.send("Playlist.Clear", {"playlistid": 1})  # playlist 1 = video
        for ep in episodes:
            await client.send("Playlist.Add", {"playlistid": 1, "item": {"episodeid": ep["episodeid"]}})
        await client.send("Player.Open", {"item": {"playlistid": 1, "position": 0}})
        return ok(
            f"Season {season_number} is playing, {len(episodes)} episodes queued.",
            {"season": season_number, "episodes_queued": len(episodes)},
        )

    @kodi_tool(mcp, "core")
    async def get_continue_watching(
        tvshow_id: Annotated[int, Field(description="tvshow_id from search_tvshow")],
    ) -> GenericResponse:
        """Finds the first unwatched episode of a TV show (specials / season 0 are skipped). Starts NOTHING: call play_episode(episode_id) afterwards."""
        from mcp_kodi.models import fail

        res = await client.send(
            "VideoLibrary.GetEpisodes",
            {
                "tvshowid": tvshow_id,
                "properties": ["title", "season", "episode", "playcount"],
            },
        )
        episodes = sorted(
            (e for e in res.get("result", {}).get("episodes", []) if (e.get("season") or 0) > 0),
            key=lambda e: (e.get("season", 0), e.get("episode", 0)),
        )
        if not episodes:
            return fail("No episodes found for this TV show.")

        nxt = next((e for e in episodes if e.get("playcount", 0) == 0), None)
        if not nxt:
            return ok(
                "All episodes of this TV show have already been watched, nothing to continue.", {"next_episode": None}
            )

        data = {
            "episode_id": nxt["episodeid"],
            "season": nxt.get("season"),
            "episode": nxt.get("episode"),
            "title": nxt.get("title"),
        }
        return ok(
            f"Next unwatched episode: season {data['season']} episode {data['episode']} '{data['title']}'. "
            f"NOT started yet: call play_episode(episode_id={data['episode_id']}) to play it.",
            {"next_episode": data},
        )
