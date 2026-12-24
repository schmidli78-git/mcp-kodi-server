# Kodi MCP Server

MCP server for Kodi media centers. Enables AI assistants to control Kodi via
the [Model Context Protocol](https://modelcontextprotocol.io) (MCP) using
Kodi's JSON-RPC interface.

**Language:** [English](README.en.md) | **Deutsch:** [README.md](README.md)

## Features

- Navigation and playback control (play/pause, stop, seek, speed, fullscreen)
- Audio tracks and subtitles
- Movie and TV show library (search, details, playback, seasons, episodes)
- Music playback control
- Kodi volume control
- Kodi PVR / live TV: channels, EPG, timers, recordings
- Composite tools that fulfil a typical media request with a single MCP call
  (e.g. "play the next episode of X", "record program Y")

All 57 tools are registered directly via the MCP standard mechanism
(`tools/list`). There is no visibility filtering.

## Requirements

- Python 3.11 or higher (3.11, 3.12, 3.13)
- Kodi with the JSON-RPC web interface enabled
  (Settings → Services → Web server → Allow remote control via HTTP)
- MCP SDK `mcp >= 2.0`

## Installation

```bash
pip install mcp-kodi-server
```

Or from source:

```bash
git clone https://github.com/schmidli78-git/mcp-kodi-server.git
cd mcp-kodi-server
pip install -e .
```

## Configuration

An example `.env` file is provided as `.env.example`. Copy it to `.env` and
fill in your values (`.env` must never end up in the repository – it is
listed in `.gitignore`):

```bash
cp .env.example .env
```

All configuration is via environment variables:

| Variable | Meaning | Default |
|---|---|---|
| `KODI_URL` | Kodi JSON-RPC endpoint | `http://localhost:8080/jsonrpc` |
| `KODI_USER` | Kodi web server user name | empty (no authentication) |
| `KODI_PASSWORD` | Kodi web server password | empty |
| `KODI_MCP_TRANSPORT` | `streamable-http` or `stdio` | `streamable-http` |
| `KODI_MCP_HOST` | MCP bind address | `127.0.0.1` |
| `KODI_MCP_PORT` | MCP port | `8080` |
| `KODI_LOG_FILE` | Optional log file path | console only |
| `KODI_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` | `INFO` |
| `KODI_REQUEST_TIMEOUT` | Request timeout in seconds | `30` |
| `KODI_RETRY_COUNT` | Retry attempts for connection errors (not for HTTP error responses or timeouts) | `3` |
| `KODI_RETRY_DELAY` | Delay between retries in seconds | `1.0` |

Invalid values are rejected immediately with a clear error message.

## Starting the server

```bash
# Streamable HTTP (default)
python -m mcp_kodi

# STDIO transport
python -m mcp_kodi --transport stdio

# Or via the console script
mcp-kodi-server
```

Command-line options `--transport`, `--host` and `--port` override the
environment variables.

### systemd service

For continuous operation, `mcp-kodi-server.service` is included in the
project. Adjust it (user, path, `.env` file) and install:

```bash
sudo cp mcp-kodi-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mcp-kodi-server
```

The service reads its configuration from the `.env` file
(`EnvironmentFile`) and restarts the server on failure.

## MCP client configuration

Example for a client that speaks streamable HTTP:

```json
{
  "mcpServers": {
    "kodi": {
      "url": "http://127.0.0.1:8080/mcp"
    }
  }
}
```

Example for a client that speaks stdio:

```json
{
  "mcpServers": {
    "kodi": {
      "command": "python",
      "args": ["-m", "mcp_kodi"],
      "env": { "KODI_MCP_TRANSPORT": "stdio" }
    }
  }
}
```

## Tool overview

The tools are grouped for documentation purposes only. The groups do **not**
control registration: all 57 tools are always offered via `tools/list`.

### Navigation and playback (core)

| Tool | Description |
|---|---|
| `send_input_command` | Navigate Kodi menus |
| `control_player` | Pause/resume, stop, next/previous |
| `set_playback_speed` | Fixed playback speed |
| `seek_relative` | Jump by a time span, verified |
| `show_player_fullscreen` | Bring playback to the foreground |
| `open_library` | Open movie/TV library |
| `get_audio_and_subtitle_streams` | List audio/subtitle tracks |
| `set_audio_stream` | Switch audio track |
| `set_subtitle` | Subtitles on/off/track |
| `get_current_playback` | What is playing now |
| `get_next_item` | Next item in the queue |
| `show_tv_notification` | Show a notification |
| `scan_video_library` | Scan the video library |

### Movies (core)

| Tool | Description |
|---|---|
| `search_movie` | Search movies |
| `get_movie_details` | Cast, plot, runtime |
| `get_random_movie` | Random pick (does not start) |
| `play_movie` | Start a movie |

### TV shows (core)

| Tool | Description |
|---|---|
| `search_tvshow` | Search TV shows |
| `search_tvshow_by_actor` | Search by actor |
| `get_tvshow_seasons` | List seasons |
| `get_tvshow_episodes` | List episodes |
| `play_episode` | Play an episode |
| `play_season` | Play a whole season |
| `get_continue_watching` | First unwatched episode (does not start) |

### Composite tools

| Tool | Description |
|---|---|
| `play_movie_by_title` | Play a movie by title (single call) |
| `play_random_movie` | Play a random movie (single call) |
| `play_next_episode` | Next unwatched episode (single call) |
| `play_season_by_title` | Play a season by title (single call) |
| `play_episode_by_number` | Play an episode by number (single call) |
| `play_next_season` | First season with unwatched episodes (single call) |
| `record_broadcast_by_title` | EPG search + timer (single call) |
| `play_recording_by_title` | Play a recording (single call) |
| `zap_to_channel_by_name` | Switch channel by name (single call) |

Composite tools never start anything on ambiguous matches; they return the
candidates instead.

### Volume (volume)

| Tool | Description |
|---|---|
| `set_volume` | Set volume percentage |
| `get_volume` | Volume and mute state |
| `toggle_mute` | Toggle mute |

### Music (music)

| Tool | Description |
|---|---|
| `control_music_player` | Control music playback |
| `open_music_library` | Open the music library |

### PVR / live TV (pvr)

| Tool | Description |
|---|---|
| `open_tv_section` | Open a live TV section |
| `get_current_channel_with_name` | Current channel |
| `get_channels` | List channels |
| `get_channel_groups` | List channel groups |
| `get_channel_details` | Channel details |
| `kodi_pvr_switch_channel` | Switch channel |
| `search_epg_by_title` | Search the EPG |
| `get_current_and_next_broadcast` | Current and next program |
| `get_broadcasts` | List broadcasts |
| `get_broadcast_details` | Broadcast details |
| `get_pvr_clients` | List PVR clients |
| `get_timers` | List timers |
| `add_timer` | Create a timer |
| `kodi_pvr_delete_timer` | Delete a timer |
| `toggle_timer` | Toggle a timer |
| `get_recordings` | List recordings |
| `get_recording_details` | Recording details |
| `toggle_recording` | Start/stop instant recording |
| `scan_channels` | Channel scan |

## Security

- The server binds to `127.0.0.1` by default. Binding to `0.0.0.0` exposes
  it to the whole network; the server has **no authentication of its own**.
  Secure it with a firewall and trusted networks only.
- Kodi credentials are provided exclusively via environment variables
  (`KODI_USER`, `KODI_PASSWORD`). They are never logged or returned in
  error messages.
- Kodi's JSON-RPC interface typically uses HTTP Basic authentication over
  plain HTTP. This is not encrypted: on untrusted networks use a VPN or an
  SSH tunnel, or restrict access to trusted networks.
- Unexpected internal errors are logged in detail but only a generic message
  is returned to MCP clients; internal details and tracebacks never leave
  the server.

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check src tests
```

## License

MIT – see [LICENSE](LICENSE).