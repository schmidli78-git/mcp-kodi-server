"""Tests for tool registration: exactly the 57 intended tools, no extras."""

import pytest

EXPECTED_TOOLS = {
    # core: navigation and playback
    "send_input_command",
    "control_player",
    "set_playback_speed",
    "seek_relative",
    "show_player_fullscreen",
    "open_library",
    "get_audio_and_subtitle_streams",
    "set_audio_stream",
    "set_subtitle",
    "get_current_playback",
    "get_next_item",
    "show_tv_notification",
    "scan_video_library",
    # core: movies
    "search_movie",
    "get_movie_details",
    "get_random_movie",
    "play_movie",
    # core: tv shows
    "search_tvshow",
    "search_tvshow_by_actor",
    "get_tvshow_seasons",
    "get_tvshow_episodes",
    "play_episode",
    "play_season",
    "get_continue_watching",
    # core: composite
    "play_movie_by_title",
    "play_next_episode",
    "play_random_movie",
    "play_season_by_title",
    "play_episode_by_number",
    "play_next_season",
    # volume
    "set_volume",
    "get_volume",
    "toggle_mute",
    # music
    "control_music_player",
    "open_music_library",
    # pvr
    "open_tv_section",
    "get_current_channel_with_name",
    "get_channels",
    "get_channel_groups",
    "get_channel_details",
    "kodi_pvr_switch_channel",
    "search_epg_by_title",
    "get_current_and_next_broadcast",
    "get_broadcasts",
    "get_broadcast_details",
    "get_pvr_clients",
    "get_timers",
    "add_timer",
    "kodi_pvr_delete_timer",
    "toggle_timer",
    "get_recordings",
    "get_recording_details",
    "toggle_recording",
    "scan_channels",
    # pvr: composite
    "record_broadcast_by_title",
    "play_recording_by_title",
    "zap_to_channel_by_name",
}


@pytest.fixture
def registered_tools(server):
    import asyncio

    return asyncio.run(server.list_tools())


def test_exactly_57_tools(registered_tools):
    assert len(registered_tools) == 57


def test_tool_names_match(registered_tools):
    names = {t.name for t in registered_tools}
    assert names == EXPECTED_TOOLS


def test_no_duplicate_names(registered_tools):
    names = [t.name for t in registered_tools]
    assert len(names) == len(set(names))


def test_no_addon_or_cumination_tools(registered_tools):
    names = {t.name for t in registered_tools}
    forbidden = [n for n in names if "addon" in n or "cumination" in n]
    assert forbidden == []


def test_all_tools_have_description(registered_tools):
    for t in registered_tools:
        assert t.description, f"{t.name} has no description"


def test_all_tools_have_input_schema(registered_tools):
    for t in registered_tools:
        assert t.input_schema and t.input_schema.get("type") == "object", f"{t.name} has no schema"


def test_no_group_filtering(server, mock_client):
    """All tools are registered regardless of any group configuration."""
    import asyncio

    tools = asyncio.run(server.list_tools())
    # volume, music and pvr tools must be present even though the old
    # default (core only) would have hidden them.
    names = {t.name for t in tools}
    assert "set_volume" in names
    assert "control_music_player" in names
    assert "get_channels" in names
