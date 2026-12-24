"""Functional tests for navigation, playback, movies, tv shows, music, volume and PVR."""

import pytest


async def call(server, tool_name, **kwargs):
    return await server.call_tool(tool_name, kwargs)


def data(result):
    return result.structured_content


# ---------------------------------------------------------------------------
# Navigation and playback
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_send_input_command(server, mock_client):
    res = await call(server, "send_input_command", command="up")
    assert data(res)["success"]
    assert mock_client.call_count("Input.Up") == 1


@pytest.mark.asyncio
async def test_control_player_pause(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": [{"playerid": 1, "type": "video"}]}
    mock_client.responses["Player.PlayPause"] = {"result": {"speed": 0}}
    res = await call(server, "control_player", action="play_pause")
    assert data(res)["success"]
    assert data(res)["data"]["paused"] is True


@pytest.mark.asyncio
async def test_control_player_no_video(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": []}
    res = await call(server, "control_player", action="play_pause")
    assert not data(res)["success"]
    assert "No video" in data(res)["message"]


@pytest.mark.asyncio
async def test_set_playback_speed_invalid(server, mock_client):
    res = await call(server, "set_playback_speed", speed=3)
    assert not data(res)["success"]
    assert "Allowed values" in data(res)["message"]


@pytest.mark.asyncio
async def test_set_playback_speed_valid(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": [{"playerid": 1, "type": "video"}]}
    mock_client.responses["Player.SetSpeed"] = {"result": {"speed": 4}}
    res = await call(server, "set_playback_speed", speed=4)
    assert data(res)["success"]
    assert data(res)["data"]["speed"] == 4


@pytest.mark.asyncio
async def test_show_player_fullscreen(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": [{"playerid": 1, "type": "video"}]}
    res = await call(server, "show_player_fullscreen")
    assert data(res)["success"]
    assert mock_client.call_count("GUI.ActivateWindow") == 1


@pytest.mark.asyncio
async def test_open_library(server, mock_client):
    res = await call(server, "open_library", section="movies")
    assert data(res)["success"]


@pytest.mark.asyncio
async def test_get_audio_and_subtitle_streams(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": [{"playerid": 1, "type": "video"}]}
    mock_client.responses["Player.GetProperties"] = {
        "result": {
            "audiostreams": [{"index": 0, "language": "eng", "name": "English", "codec": "aac", "channels": 2}],
            "currentaudiostream": {"index": 0},
            "subtitles": [{"index": 0, "language": "ger", "name": "German"}],
            "currentsubtitle": {"index": 0},
            "subtitleenabled": True,
        }
    }
    res = await call(server, "get_audio_and_subtitle_streams")
    d = data(res)["data"]
    assert len(d["audio_streams"]) == 1
    assert d["audio_streams"][0]["active"] is True
    assert d["subtitles_enabled"] is True


@pytest.mark.asyncio
async def test_set_audio_stream_invalid(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": [{"playerid": 1, "type": "video"}]}
    res = await call(server, "set_audio_stream", stream="bogus")
    assert not data(res)["success"]
    assert "Invalid value" in data(res)["message"]


@pytest.mark.asyncio
async def test_set_subtitle(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": [{"playerid": 1, "type": "video"}]}
    res = await call(server, "set_subtitle", subtitle="on")
    assert data(res)["success"]


@pytest.mark.asyncio
async def test_get_current_playback_nothing(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": []}
    res = await call(server, "get_current_playback")
    assert data(res)["data"]["playing"] is False


@pytest.mark.asyncio
async def test_get_current_playback_playing(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": [{"playerid": 1, "type": "video"}]}
    mock_client.responses["Player.GetProperties"] = {
        "result": {
            "speed": 1,
            "percentage": 50,
            "time": {"hours": 0, "minutes": 30, "seconds": 0},
            "totaltime": {"hours": 1, "minutes": 0, "seconds": 0},
        }
    }
    mock_client.responses["Player.GetItem"] = {
        "result": {
            "item": {
                "type": "movie",
                "title": "Test Movie",
                "year": 2020,
                "cast": [{"name": "Actor One"}],
                "plot": "A plot.",
            }
        }
    }
    res = await call(server, "get_current_playback")
    d = data(res)["data"]
    assert d["playing"] is True
    assert d["title"] == "Test Movie"
    assert d["progress_percent"] == 50


@pytest.mark.asyncio
async def test_get_next_item_empty_queue(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": [{"playerid": 1, "type": "video"}]}
    mock_client.responses["Player.GetProperties"] = {"result": {"position": 0}}
    mock_client.responses["Playlist.GetItems"] = {"result": {"items": []}}
    res = await call(server, "get_next_item")
    assert data(res)["data"]["next_item"] is None


@pytest.mark.asyncio
async def test_show_tv_notification(server, mock_client):
    res = await call(server, "show_tv_notification", message="Hello")
    assert data(res)["success"]
    assert mock_client.call_count("GUI.ShowNotification") == 1


@pytest.mark.asyncio
async def test_scan_video_library(server, mock_client):
    res = await call(server, "scan_video_library")
    assert data(res)["success"]
    assert mock_client.call_count("VideoLibrary.Scan") == 1


# ---------------------------------------------------------------------------
# Movies
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_search_movie(server, mock_client):
    mock_client.responses["VideoLibrary.GetMovies"] = {
        "result": {
            "movies": [{"movieid": 1, "title": "Test Movie", "year": 2020, "playcount": 0}],
            "limits": {"total": 1},
        }
    }
    res = await call(server, "search_movie", title="Test Movie")
    d = data(res)["data"]
    assert d["total"] == 1
    assert d["movies"][0]["exact_title_match"] is True


@pytest.mark.asyncio
async def test_get_movie_details(server, mock_client):
    mock_client.responses["VideoLibrary.GetMovieDetails"] = {
        "result": {
            "moviedetails": {
                "title": "Test Movie",
                "year": 2020,
                "playcount": 0,
                "runtime": 7200,
                "director": ["Dir"],
                "studio": ["Stu"],
                "genre": ["Action"],
                "cast": [{"name": "A"}, {"name": "B"}],
                "plot": "Plot text",
            }
        }
    }
    res = await call(server, "get_movie_details", movie_id=1)
    d = data(res)["data"]
    assert d["runtime_minutes"] == 120
    assert d["cast"] == ["A", "B"]


@pytest.mark.asyncio
async def test_play_movie(server, mock_client):
    res = await call(server, "play_movie", movie_id=42)
    assert data(res)["success"]
    assert mock_client.call_count("Player.Open") == 1


@pytest.mark.asyncio
async def test_get_random_movie(server, mock_client):
    mock_client.responses["VideoLibrary.GetMovies"] = {
        "result": {
            "movies": [{"movieid": 7, "title": "Random", "year": 2021, "rating": 8.0, "runtime": 6000}],
        }
    }
    res = await call(server, "get_random_movie")
    assert data(res)["data"]["movie"]["movie_id"] == 7


# ---------------------------------------------------------------------------
# TV shows
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_search_tvshow(server, mock_client):
    mock_client.responses["VideoLibrary.GetTVShows"] = {
        "result": {
            "tvshows": [
                {"tvshowid": 1, "title": "Breaking Bad", "year": 2008},
            ]
        }
    }
    mock_client.responses["VideoLibrary.GetTVShowDetails"] = {
        "result": {
            "tvshowdetails": {
                "episode": 62,
                "watchedepisodes": 10,
            }
        }
    }
    res = await call(server, "search_tvshow", title="Breaking Bad")
    d = data(res)["data"]
    assert d["tvshows"][0]["episodes"] == 62
    assert d["tvshows"][0]["unwatched_episodes"] == 52


@pytest.mark.asyncio
async def test_get_tvshow_seasons(server, mock_client):
    mock_client.responses["VideoLibrary.GetSeasons"] = {
        "result": {
            "seasons": [
                {"season": 1, "episode": 8},
                {"season": 2, "episode": 10},
            ]
        }
    }
    res = await call(server, "get_tvshow_seasons", tvshow_id=1)
    assert len(data(res)["data"]["seasons"]) == 2


@pytest.mark.asyncio
async def test_play_season(server, mock_client):
    mock_client.responses["VideoLibrary.GetEpisodes"] = {
        "result": {
            "episodes": [
                {"episodeid": 10, "episode": 1},
                {"episodeid": 11, "episode": 2},
            ]
        }
    }
    res = await call(server, "play_season", tvshow_id=1, season_number=1)
    assert data(res)["success"]
    assert data(res)["data"]["episodes_queued"] == 2
    assert mock_client.call_count("Playlist.Add") == 2


@pytest.mark.asyncio
async def test_get_continue_watching(server, mock_client):
    mock_client.responses["VideoLibrary.GetEpisodes"] = {
        "result": {
            "episodes": [
                {"episodeid": 1, "season": 1, "episode": 1, "playcount": 1, "title": "E1"},
                {"episodeid": 2, "season": 1, "episode": 2, "playcount": 0, "title": "E2"},
            ]
        }
    }
    res = await call(server, "get_continue_watching", tvshow_id=1)
    d = data(res)["data"]
    assert d["next_episode"]["episode_id"] == 2


# ---------------------------------------------------------------------------
# Music and volume
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_control_music_player(server, mock_client):
    mock_client.responses["Player.GetActivePlayers"] = {"result": [{"playerid": 2, "type": "audio"}]}
    mock_client.responses["Player.PlayPause"] = {"result": {"speed": 0}}
    res = await call(server, "control_music_player", action="play_pause")
    assert data(res)["success"]


@pytest.mark.asyncio
async def test_open_music_library(server, mock_client):
    res = await call(server, "open_music_library")
    assert data(res)["success"]


@pytest.mark.asyncio
async def test_set_volume(server, mock_client):
    res = await call(server, "set_volume", volume=50)
    assert data(res)["data"]["volume"] == 50


@pytest.mark.asyncio
async def test_get_volume(server, mock_client):
    mock_client.responses["Application.GetProperties"] = {"result": {"volume": 70, "mute": False}}
    res = await call(server, "get_volume")
    assert data(res)["data"]["volume"] == 70


@pytest.mark.asyncio
async def test_toggle_mute(server, mock_client):
    mock_client.responses["Application.SetMute"] = {"result": True}
    res = await call(server, "toggle_mute")
    assert data(res)["data"]["muted"] is True


# ---------------------------------------------------------------------------
# PVR
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_get_channels(server, mock_client):
    mock_client.responses["PVR.GetChannels"] = {
        "result": {
            "channels": [
                {"channelid": 1, "channel": "Das Erste", "channelnumber": 100, "broadcastnow": {"title": "Tagesschau"}},
            ]
        }
    }
    res = await call(server, "get_channels")
    d = data(res)["data"]
    assert d["total"] == 1
    assert d["channels"][0]["now"] == "Tagesschau"


@pytest.mark.asyncio
async def test_kodi_pvr_switch_channel(server, mock_client):
    res = await call(server, "kodi_pvr_switch_channel", channel_id=5)
    assert data(res)["success"]
    assert mock_client.call_count("Player.Open") == 1


@pytest.mark.asyncio
async def test_search_epg_by_title(server, mock_client):
    mock_client.responses["PVR.GetChannels"] = {
        "result": {
            "channels": [
                {"channelid": 1},
                {"channelid": 2},
            ]
        }
    }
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
                {
                    "broadcastid": 11,
                    "title": "Sports",
                    "starttime": "2026-01-01 21:00:00",
                    "endtime": "2026-01-01 22:00:00",
                    "plot": "Sports news",
                },
            ]
        }
    }
    res = await call(server, "search_epg_by_title", query="News")
    d = data(res)["data"]
    assert d["total"] >= 1


@pytest.mark.asyncio
async def test_add_timer(server, mock_client):
    res = await call(server, "add_timer", broadcast_id=10)
    assert data(res)["success"]
    assert mock_client.call_count("PVR.AddTimer") == 1


@pytest.mark.asyncio
async def test_get_recordings(server, mock_client):
    mock_client.responses["PVR.GetRecordings"] = {
        "result": {
            "recordings": [
                {
                    "recordingid": 1,
                    "title": "Rec",
                    "channel": "One",
                    "starttime": "2026-01-01 20:00:00",
                    "playcount": 0,
                },
            ]
        }
    }
    res = await call(server, "get_recordings")
    assert len(data(res)["data"]["recordings"]) == 1


@pytest.mark.asyncio
async def test_toggle_recording(server, mock_client):
    res = await call(server, "toggle_recording", record=True)
    assert data(res)["success"]
    assert mock_client.call_count("PVR.Record") == 1
