"""Tests for the composite tools: single-call intents and ambiguity handling."""

import pytest


async def call(server, tool_name, **kwargs):
    return await server.call_tool(tool_name, kwargs)


def data(result):
    return result.structured_content


# ---------------------------------------------------------------------------
# play_movie_by_title
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_play_movie_by_title_exact(server, mock_client):
    mock_client.responses["VideoLibrary.GetMovies"] = {
        "result": {
            "movies": [
                {"movieid": 1, "title": "The Matrix", "year": 1999, "playcount": 0},
            ]
        }
    }
    res = await call(server, "play_movie_by_title", title="The Matrix")
    d = data(res)
    assert d["success"]
    assert d["data"]["started"] is True
    assert mock_client.call_count("Player.Open") == 1


@pytest.mark.asyncio
async def test_play_movie_by_title_ambiguous(server, mock_client):
    mock_client.responses["VideoLibrary.GetMovies"] = {
        "result": {
            "movies": [
                {"movieid": 1, "title": "Matrix Reloaded", "year": 2003, "playcount": 0},
                {"movieid": 2, "title": "Matrix Revolutions", "year": 2003, "playcount": 0},
            ]
        }
    }
    res = await call(server, "play_movie_by_title", title="Matrix")
    d = data(res)
    assert not d["success"]
    assert d["data"]["started"] is False
    assert len(d["data"]["candidates"]) == 2
    assert mock_client.call_count("Player.Open") == 0  # nothing started


@pytest.mark.asyncio
async def test_play_movie_by_title_empty_title(server, mock_client):
    res = await call(server, "play_movie_by_title", title="  ")
    assert not data(res)["success"]


# ---------------------------------------------------------------------------
# play_next_episode
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_play_next_episode(server, mock_client):
    mock_client.responses["VideoLibrary.GetTVShows"] = {
        "result": {
            "tvshows": [
                {"tvshowid": 1, "title": "Breaking Bad", "year": 2008},
            ]
        }
    }
    mock_client.responses["VideoLibrary.GetEpisodes"] = {
        "result": {
            "episodes": [
                {"episodeid": 1, "season": 1, "episode": 1, "playcount": 1, "title": "Pilot"},
                {"episodeid": 2, "season": 1, "episode": 2, "playcount": 0, "title": "The Cat"},
            ]
        }
    }
    res = await call(server, "play_next_episode", show_title="Breaking Bad")
    d = data(res)
    assert d["data"]["started"] is True
    assert d["data"]["episode_id"] == 2


@pytest.mark.asyncio
async def test_play_next_episode_all_watched(server, mock_client):
    mock_client.responses["VideoLibrary.GetTVShows"] = {
        "result": {
            "tvshows": [
                {"tvshowid": 1, "title": "Done", "year": 2020},
            ]
        }
    }
    mock_client.responses["VideoLibrary.GetEpisodes"] = {
        "result": {
            "episodes": [
                {"episodeid": 1, "season": 1, "episode": 1, "playcount": 1, "title": "E1"},
            ]
        }
    }
    res = await call(server, "play_next_episode", show_title="Done")
    assert data(res)["data"]["started"] is False


@pytest.mark.asyncio
async def test_play_next_episode_ambiguous(server, mock_client):
    # Two shows that both contain the search term but neither matches exactly.
    mock_client.responses["VideoLibrary.GetTVShows"] = {
        "result": {
            "tvshows": [
                {"tvshowid": 1, "title": "Star Trek Discovery", "year": 2017},
                {"tvshowid": 2, "title": "Star Trek Picard", "year": 2020},
            ]
        }
    }
    res = await call(server, "play_next_episode", show_title="Trek")
    d = data(res)
    assert not d["success"]
    assert d["data"]["started"] is False
    assert mock_client.call_count("Player.Open") == 0


# ---------------------------------------------------------------------------
# play_random_movie
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_play_random_movie(server, mock_client):
    mock_client.responses["VideoLibrary.GetMovies"] = {
        "result": {
            "movies": [
                {"movieid": 9, "title": "Random Pick", "year": 2022},
            ]
        }
    }
    res = await call(server, "play_random_movie")
    assert data(res)["data"]["started"] is True
    assert mock_client.call_count("Player.Open") == 1


# ---------------------------------------------------------------------------
# play_season_by_title / play_episode_by_number / play_next_season
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_play_season_by_title(server, mock_client):
    mock_client.responses["VideoLibrary.GetTVShows"] = {
        "result": {
            "tvshows": [
                {"tvshowid": 1, "title": "Dark", "year": 2017},
            ]
        }
    }
    mock_client.responses["VideoLibrary.GetEpisodes"] = {
        "result": {
            "episodes": [
                {"episodeid": 1, "episode": 1},
                {"episodeid": 2, "episode": 2},
            ]
        }
    }
    res = await call(server, "play_season_by_title", show_title="Dark", season=1)
    assert data(res)["data"]["started"] is True
    assert data(res)["data"]["episodes_queued"] == 2


@pytest.mark.asyncio
async def test_play_episode_by_number(server, mock_client):
    mock_client.responses["VideoLibrary.GetTVShows"] = {
        "result": {
            "tvshows": [
                {"tvshowid": 1, "title": "Dark", "year": 2017},
            ]
        }
    }
    mock_client.responses["VideoLibrary.GetEpisodes"] = {
        "result": {
            "episodes": [
                {"episodeid": 5, "episode": 3, "title": "E3", "season": 1, "playcount": 0},
            ]
        }
    }
    res = await call(server, "play_episode_by_number", show_title="Dark", season=1, episode=3)
    assert data(res)["data"]["started"] is True
    assert data(res)["data"]["episode_id"] == 5


@pytest.mark.asyncio
async def test_play_next_season_skips_watched(server, mock_client):
    mock_client.responses["VideoLibrary.GetTVShows"] = {
        "result": {
            "tvshows": [
                {"tvshowid": 1, "title": "Show", "year": 2020},
            ]
        }
    }
    mock_client.responses["VideoLibrary.GetSeasons"] = {
        "result": {
            "seasons": [
                {"season": 1, "episode": 5},
                {"season": 2, "episode": 5},
            ]
        }
    }

    def episodes(params):
        if params.get("season") == 1:
            return {"result": {"episodes": [{"episodeid": i, "episode": i, "playcount": 1} for i in range(1, 6)]}}
        return {"result": {"episodes": [{"episodeid": i, "episode": i, "playcount": 0} for i in range(1, 6)]}}

    # Route by season parameter
    original_send = mock_client.send

    async def smart_send(method, params=None):
        if method == "VideoLibrary.GetEpisodes" and params:
            return episodes(params)
        return await original_send(method, params)

    mock_client.send = smart_send
    res = await call(server, "play_next_season", show_title="Show")
    d = data(res)
    assert d["data"]["started"] is True
    assert d["data"]["season"] == 2


# ---------------------------------------------------------------------------
# PVR composites
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_record_broadcast_by_title_single(server, mock_client):
    mock_client.responses["PVR.GetChannels"] = {"result": {"channels": [{"channelid": 1}]}}
    mock_client.responses["PVR.GetBroadcasts"] = {
        "result": {
            "broadcasts": [
                {
                    "broadcastid": 10,
                    "title": "News",
                    "starttime": "2026-01-01 20:00:00",
                    "endtime": "2026-01-01 20:45:00",
                    "plot": "Daily news",
                },
            ]
        }
    }
    res = await call(server, "record_broadcast_by_title", query="News")
    d = data(res)
    assert d["data"]["started"] is True
    assert mock_client.call_count("PVR.AddTimer") == 1


@pytest.mark.asyncio
async def test_record_broadcast_by_title_ambiguous(server, mock_client):
    mock_client.responses["PVR.GetChannels"] = {"result": {"channels": [{"channelid": 1}, {"channelid": 2}]}}
    mock_client.responses["PVR.GetBroadcasts"] = {
        "result": {
            "broadcasts": [
                {
                    "broadcastid": 10,
                    "title": "News One",
                    "starttime": "2026-01-01 20:00:00",
                    "endtime": "2026-01-01 20:45:00",
                    "plot": "x",
                },
                {
                    "broadcastid": 11,
                    "title": "News Two",
                    "starttime": "2026-01-01 21:00:00",
                    "endtime": "2026-01-01 21:45:00",
                    "plot": "y",
                },
            ]
        }
    }
    res = await call(server, "record_broadcast_by_title", query="News")
    d = data(res)
    assert not d["success"]
    assert d["data"]["started"] is False
    assert mock_client.call_count("PVR.AddTimer") == 0


@pytest.mark.asyncio
async def test_play_recording_by_title_newest(server, mock_client):
    mock_client.responses["PVR.GetRecordings"] = {
        "result": {
            "recordings": [
                {"recordingid": 1, "title": "Old", "starttime": "2026-01-01 20:00:00"},
                {"recordingid": 2, "title": "New", "starttime": "2026-01-02 20:00:00"},
            ]
        }
    }
    res = await call(server, "play_recording_by_title")
    assert data(res)["data"]["recording_id"] == 2


@pytest.mark.asyncio
async def test_play_recording_by_title_ambiguous(server, mock_client):
    mock_client.responses["PVR.GetRecordings"] = {
        "result": {
            "recordings": [
                {"recordingid": 1, "title": "News A", "starttime": "2026-01-01 20:00:00"},
                {"recordingid": 2, "title": "News B", "starttime": "2026-01-02 20:00:00"},
            ]
        }
    }
    res = await call(server, "play_recording_by_title", title="News")
    d = data(res)
    assert not d["success"]
    assert mock_client.call_count("Player.Open") == 0


@pytest.mark.asyncio
async def test_zap_to_channel_by_name_exact(server, mock_client):
    mock_client.responses["PVR.GetChannels"] = {
        "result": {
            "channels": [
                {"channelid": 1, "channel": "ZDF", "channelnumber": 100},
                {"channelid": 2, "channel": "ZDFneo", "channelnumber": 101},
            ]
        }
    }
    res = await call(server, "zap_to_channel_by_name", name="ZDF")
    d = data(res)
    assert d["data"]["started"] is True
    assert d["data"]["channel_id"] == 1


@pytest.mark.asyncio
async def test_zap_to_channel_by_name_partial(server, mock_client):
    mock_client.responses["PVR.GetChannels"] = {
        "result": {
            "channels": [
                {"channelid": 3, "channel": " arte ", "channelnumber": 102},
            ]
        }
    }
    res = await call(server, "zap_to_channel_by_name", name="arte")
    assert data(res)["data"]["started"] is True


@pytest.mark.asyncio
async def test_zap_to_channel_by_name_ambiguous(server, mock_client):
    mock_client.responses["PVR.GetChannels"] = {
        "result": {
            "channels": [
                {"channelid": 1, "channel": "ZDF", "channelnumber": 100},
                {"channelid": 2, "channel": "ZDFneo", "channelnumber": 101},
            ]
        }
    }
    res = await call(server, "zap_to_channel_by_name", name="ZDF")
    # "ZDF" exact match wins over partial "ZDFneo"
    assert data(res)["data"]["started"] is True
    assert data(res)["data"]["channel_id"] == 1
