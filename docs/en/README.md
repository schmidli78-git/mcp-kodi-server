# Documentation

This directory contains the documentation in German (`de/`) and English
(`en/`). The content of both languages is identical.

## Contents

- `de/` – German documentation
- `en/` – English documentation

The main documentation (installation, configuration, tool overview, security)
is in the project root:

- `README.md` (German)
- `README.en.md` (English)

## Tool overview

All 57 tools are registered directly via the MCP standard mechanism
(`tools/list`). The groups below are for documentation only and do not
control registration.

### Groups

| Group | Tools | Area |
|---|---:|---|
| core | 30 | Navigation, playback, movies, TV shows, notifications, library scan |
| volume | 3 | Kodi's own volume |
| music | 2 | Music playback in Kodi |
| pvr | 22 | Live TV, EPG, timers, recordings |

### Composite tools

The composite tools collapse a common multi-step workflow into a single MCP
call. On ambiguous matches they return candidates instead of guessing.

| Tool | Replaces |
|---|---|
| `play_movie_by_title` | search_movie → play_movie |
| `play_random_movie` | get_random_movie → play_movie |
| `play_next_episode` | search_tvshow → get_continue_watching → play_episode |
| `play_season_by_title` | search_tvshow → play_season |
| `play_episode_by_number` | search_tvshow → get_tvshow_episodes → play_episode |
| `play_next_season` | search_tvshow → get_tvshow_seasons → play_season |
| `record_broadcast_by_title` | search_epg_by_title → add_timer |
| `play_recording_by_title` | get_recordings → Player.Open |
| `zap_to_channel_by_name` | get_channels → kodi_pvr_switch_channel |