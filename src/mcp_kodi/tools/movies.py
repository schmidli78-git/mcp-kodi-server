"""Movie tools (group: core).

Responses are deliberately small (no cast, no thumbnails, no plot) so the
language model is not flooded with thousands of tokens per search.
"""

from typing import Annotated

from pydantic import Field

from mcp_kodi.client import KodiClient
from mcp_kodi.helpers import build_filter, clamp_limit, norm, rule
from mcp_kodi.models import GenericResponse, ok
from mcp_kodi.registry import kodi_tool


def register(mcp, client: KodiClient) -> None:
    """Register the movie tools."""

    @kodi_tool(mcp, "core")
    async def search_movie(
        title: Annotated[
            str | None,
            Field(
                description="Movie title or part of it (localized title or original title). For a title search set ONLY this parameter."
            ),
        ] = None,
        actor: Annotated[str | None, Field(description="Name of an actor, e.g. Tom Cruise")] = None,
        genre: Annotated[str | None, Field(description="Genre, e.g. Action or Comedy")] = None,
        year: Annotated[int | None, Field(description="Exact release year, e.g. 2014")] = None,
        min_rating: Annotated[float | None, Field(description="Minimum rating, e.g. 8.0")] = None,
        studio: Annotated[str | None, Field(description="Production studio, e.g. Disney")] = None,
        country: Annotated[str | None, Field(description="Production country, e.g. Germany")] = None,
        unwatched_only: Annotated[bool, Field(description="True = only unwatched movies")] = False,
        inprogress_only: Annotated[
            bool, Field(description="True = only movies that were started but not finished")
        ] = False,
        recently_added: Annotated[bool, Field(description="True = most recently added movies, newest first")] = False,
        limit: Annotated[int, Field(description="Maximum number of results (default 10, at most 25)")] = 10,
    ) -> GenericResponse:
        """Searches movies in the library. Returns movie_id, title, year and watched for each result. exact_title_match=true marks the result whose title exactly matches the search title. Start with play_movie(movie_id), get cast and plot with get_movie_details(movie_id)."""
        rules: list[dict] = []
        if title:
            rules.append({"or": [rule("title", "contains", title), rule("originaltitle", "contains", title)]})
        if studio:
            rules.append(rule("studio", "contains", studio))
        if actor:
            rules.append(rule("actor", "contains", actor))
        if genre:
            rules.append(rule("genre", "contains", genre))
        if year:
            rules.append(rule("year", "is", str(year)))
        if min_rating:
            rules.append(rule("rating", "greaterthan", str(min_rating)))
        if unwatched_only:
            rules.append(rule("playcount", "is", "0"))
        if inprogress_only:
            rules.append({"field": "inprogress", "operator": "true", "value": ""})
        if country:
            rules.append(rule("country", "is", country))

        params: dict = {
            "properties": ["title", "originaltitle", "year", "playcount"],
            "limits": {"start": 0, "end": clamp_limit(limit)},
            "sort": (
                {"method": "dateadded", "order": "descending"}
                if recently_added
                else {"method": "title", "order": "ascending", "ignorearticle": True}
            ),
        }
        flt = build_filter(rules)
        if flt:
            params["filter"] = flt

        res = await client.send("VideoLibrary.GetMovies", params)
        result = res.get("result", {})
        movies = result.get("movies", [])
        total = result.get("limits", {}).get("total", len(movies))
        if not movies:
            return ok("No matching movies found in the library.", {"movies": [], "total": 0})

        wanted = norm(title) if title else ""
        slim = []
        for m in movies:
            item = {
                "movie_id": m["movieid"],
                "title": m.get("title"),
                "year": m.get("year"),
                "watched": m.get("playcount", 0) > 0,
            }
            if wanted and wanted in (norm(m.get("title")), norm(m.get("originaltitle"))):
                item["exact_title_match"] = True
            slim.append(item)

        if len(slim) == 1:
            status = "already watched" if slim[0]["watched"] else "not watched yet"
            msg = f"Found movie '{slim[0]['title']}' ({slim[0]['year']}), {status}."
        else:
            msg = f"{total} movies found, {len(slim)} listed."
        return ok(msg, {"movies": slim, "total": total})

    @kodi_tool(mcp, "core")
    async def get_movie_details(
        movie_id: Annotated[int, Field(description="movie_id from search_movie")],
    ) -> GenericResponse:
        """Returns cast (first 8 names), director, plot (shortened), runtime in minutes, studio and genre of a movie."""
        res = await client.send(
            "VideoLibrary.GetMovieDetails",
            {
                "movieid": movie_id,
                "properties": ["title", "year", "cast", "director", "plot", "runtime", "studio", "genre", "playcount"],
            },
        )
        d = res.get("result", {}).get("moviedetails", {})
        data = {
            "movie_id": movie_id,
            "title": d.get("title"),
            "year": d.get("year"),
            "watched": d.get("playcount", 0) > 0,
            "runtime_minutes": (d.get("runtime", 0) or 0) // 60,
            "director": d.get("director", []),
            "studio": d.get("studio", []),
            "genre": d.get("genre", []),
            "cast": [c.get("name", "") for c in d.get("cast", [])[:8]],
            "plot": (d.get("plot") or "")[:600],
        }
        return ok(f"Retrieved details for '{data['title']}'.", data)

    @kodi_tool(mcp, "core")
    async def get_random_movie(
        genre: Annotated[str | None, Field(description="Optional genre, e.g. Action")] = None,
        unwatched_only: Annotated[bool, Field(description="True (default) = only unwatched movies")] = True,
    ) -> GenericResponse:
        """Picks a random movie from the library. Does NOT start it: call play_movie(movie_id) afterwards."""
        rules: list[dict] = []
        if genre:
            rules.append(rule("genre", "contains", genre))
        if unwatched_only:
            rules.append(rule("playcount", "is", "0"))
        params: dict = {
            "properties": ["title", "year", "rating", "runtime"],
            "sort": {"method": "random"},
            "limits": {"start": 0, "end": 1},
        }
        flt = build_filter(rules)
        if flt:
            params["filter"] = flt

        res = await client.send("VideoLibrary.GetMovies", params)
        movies = res.get("result", {}).get("movies", [])
        if not movies:
            return ok("No matching movie found for a random pick.", {"movie": None})

        m = movies[0]
        runtime_min = (m.get("runtime", 0) or 0) // 60
        rating = round(float(m.get("rating") or 0), 1)
        movie = {
            "movie_id": m["movieid"],
            "title": m.get("title"),
            "year": m.get("year"),
            "runtime_minutes": runtime_min,
            "rating": rating,
        }
        return ok(
            f"Random pick: '{movie['title']}' ({movie['year']}), rating {rating}, {runtime_min} minutes. "
            f"NOT started yet: call play_movie(movie_id={movie['movie_id']}) to play it.",
            {"movie": movie},
        )

    @kodi_tool(mcp, "core")
    async def play_movie(
        movie_id: Annotated[int, Field(description="movie_id from search_movie")],
        resume: Annotated[
            bool,
            Field(
                description="True (default) = resume where the movie was last stopped, if applicable; False = start from the beginning"
            ),
        ] = True,
    ) -> GenericResponse:
        """Starts a movie on Kodi."""
        params: dict = {"item": {"movieid": movie_id}}
        if resume:
            params["options"] = {"resume": True}
        await client.send("Player.Open", params)
        return ok(f"Movie (movie_id {movie_id}) started.")
