# Kodi MCP Server

MCP-Server für Kodi-Mediacenter. Ermöglicht KI-Assistenten die Steuerung von
Kodi über das [Model Context Protocol](https://modelcontextprotocol.io) (MCP)
mittels der Kodi-JSON-RPC-Schnittstelle.

**Sprache:** [Deutsch](README.md) | **English:** [README.en.md](README.en.md)

## Funktionen

- Navigation und Wiedergabesteuerung (Play/Pause, Stopp, Springen, Geschwindigkeit, Vollbild)
- Audio-Spuren und Untertitel
- Film- und Serienbibliothek (Suche, Details, Wiedergabe, Staffeln, Episoden)
- Musik-Wiedergabe-Steuerung
- Kodi-Lautstärkeregelung
- Kodi PVR / Live-TV: Kanäle, EPG, Timer, Aufnahmen
- Zusammengesetzte Tools, die einen typischen Medienwunsch mit einem einzigen
  MCP-Aufruf erfüllen (z. B. „spiele die nächste Episode von X", „nimm Sendung Y auf")

Alle 57 Tools werden direkt über den MCP-Standardmechanismus (`tools/list`)
angeboten. Es gibt keine Sichtbarkeitsfilterung.

## Voraussetzungen

- Python 3.11 oder höher (3.11, 3.12, 3.13)
- Kodi mit aktivierter JSON-RPC-Webschnittstelle
  (Einstellungen → Dienste → Webserver → Fernsteuerung via HTTP erlauben)
- MCP-SDK `mcp >= 2.0`

## Installation

```bash
pip install mcp-kodi-server
```

Oder aus dem Quellcode:

```bash
git clone https://github.com/schmidli78-git/mcp-kodi-server.git
cd mcp-kodi-server
pip install -e .
```

## Konfiguration

Eine Beispiel-`.env`-Datei liegt als `.env.example` im Projekt. Kopiere sie
nach `.env` und trage deine Werte ein (`.env` darf niemals ins Repository
gelangen – sie ist in der `.gitignore`):

```bash
cp .env.example .env
```

Die Konfiguration erfolgt über Umgebungsvariablen:

| Variable | Bedeutung | Standard |
|---|---|---|
| `KODI_URL` | Kodi-JSON-RPC-Endpunkt | `http://localhost:8080/jsonrpc` |
| `KODI_USER` | Kodi-Webserver-Benutzername | leer (keine Authentifizierung) |
| `KODI_PASSWORD` | Kodi-Webserver-Passwort | leer |
| `KODI_MCP_TRANSPORT` | `streamable-http` oder `stdio` | `streamable-http` |
| `KODI_MCP_HOST` | MCP-Bind-Adresse | `127.0.0.1` |
| `KODI_MCP_PORT` | MCP-Port | `8080` |
| `KODI_LOG_FILE` | Optionaler Logdateipfad | nur Konsole |
| `KODI_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` | `INFO` |
| `KODI_REQUEST_TIMEOUT` | Request-Timeout in Sekunden | `30` |
| `KODI_RETRY_COUNT` | Wiederholungsversuche bei Verbindungsfehlern (nicht bei HTTP-Fehlerantworten oder Timeouts) | `3` |
| `KODI_RETRY_DELAY` | Verzögerung zwischen Wiederholungen in Sekunden | `1.0` |

Ungültige Werte werden sofort mit einer klaren Fehlermeldung abgewiesen.

## Server starten

```bash
# Streamable HTTP (Standard)
python -m mcp_kodi

# STDIO-Transport
python -m mcp_kodi --transport stdio

# Oder über das Console-Script
mcp-kodi-server
```

Die Kommandozeilenoptionen `--transport`, `--host` und `--port` überschreiben
die Umgebungsvariablen.

### systemd-Service

Für den Dauerbetrieb liegt `mcp-kodi-server.service` im Projekt. Anpassen
(Benutzer, Pfad, `.env`-Datei) und installieren:

```bash
sudo cp mcp-kodi-server.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now mcp-kodi-server
```

Der Service liest die Konfiguration aus der `.env`-Datei
(`EnvironmentFile`) und startet den Server mit Restart bei Fehlern.

## MCP-Client-Konfiguration

Beispiel für einen Client, der Streamable HTTP spricht:

```json
{
  "mcpServers": {
    "kodi": {
      "url": "http://127.0.0.1:8080/mcp"
    }
  }
}
```

Beispiel für einen Client, der STDIO spricht:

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

## Tool-Übersicht

Die Tools sind nur zur Dokumentation gruppiert. Die Gruppen steuern **keine**
Registrierung: alle 57 Tools werden immer über `tools/list` angeboten.

### Navigation und Wiedergabe (core)

| Tool | Beschreibung |
|---|---|
| `send_input_command` | Kodi-Menü navigieren |
| `control_player` | Pause/Resume, Stopp, vor/zurück |
| `set_playback_speed` | Fixe Wiedergabegeschwindigkeit |
| `seek_relative` | Relativer Sprung, verifiziert |
| `show_player_fullscreen` | Wiedergabe in den Vordergrund |
| `open_library` | Film-/Serienbibliothek öffnen |
| `get_audio_and_subtitle_streams` | Audio-/Untertitelspuren auflisten |
| `set_audio_stream` | Audio-Spur wechseln |
| `set_subtitle` | Untertitel an/aus/Spur |
| `get_current_playback` | Was läuft gerade |
| `get_next_item` | Nächstes Element in der Warteschlange |
| `show_tv_notification` | Benachrichtigung anzeigen |
| `scan_video_library` | Video-Bibliothek scannen |

### Filme (core)

| Tool | Beschreibung |
|---|---|
| `search_movie` | Filme suchen |
| `get_movie_details` | Cast, Plot, Laufzeit |
| `get_random_movie` | Zufallsfilm (startet nicht) |
| `play_movie` | Film starten |

### Serien (core)

| Tool | Beschreibung |
|---|---|
| `search_tvshow` | Serien suchen |
| `search_tvshow_by_actor` | Suche nach Schauspieler |
| `get_tvshow_seasons` | Staffeln auflisten |
| `get_tvshow_episodes` | Episoden auflisten |
| `play_episode` | Episode abspielen |
| `play_season` | Ganze Staffel abspielen |
| `get_continue_watching` | Erste ungesehene Episode (startet nicht) |

### Zusammengesetzte Tools

| Tool | Beschreibung |
|---|---|
| `play_movie_by_title` | Film per Titel abspielen (ein Aufruf) |
| `play_random_movie` | Zufallsfilm abspielen (ein Aufruf) |
| `play_next_episode` | Nächste ungesehene Episode (ein Aufruf) |
| `play_season_by_title` | Staffel per Titel abspielen (ein Aufruf) |
| `play_episode_by_number` | Episode per Nummer abspielen (ein Aufruf) |
| `play_next_season` | Erste Staffel mit ungesehenen Folgen (ein Aufruf) |
| `record_broadcast_by_title` | EPG-Suche + Timer (ein Aufruf) |
| `play_recording_by_title` | Aufnahme abspielen (ein Aufruf) |
| `zap_to_channel_by_name` | Kanal per Name wechseln (ein Aufruf) |

Zusammengesetzte Tools starten bei mehrdeutigen Treffern nichts; sie geben
stattdessen die Kandidaten zurück.

### Lautstärke (volume)

| Tool | Beschreibung |
|---|---|
| `set_volume` | Lautstärke in Prozent setzen |
| `get_volume` | Lautstärke und Mute-Status |
| `toggle_mute` | Mute umschalten |

### Musik (music)

| Tool | Beschreibung |
|---|---|
| `control_music_player` | Musik-Wiedergabe steuern |
| `open_music_library` | Musikbibliothek öffnen |

### PVR / Live-TV (pvr)

| Tool | Beschreibung |
|---|---|
| `open_tv_section` | Live-TV-Bereich öffnen |
| `get_current_channel_with_name` | Aktiver Kanal |
| `get_channels` | Kanäle auflisten |
| `get_channel_groups` | Kanalgruppen auflisten |
| `get_channel_details` | Kanaldetails |
| `kodi_pvr_switch_channel` | Kanal wechseln |
| `search_epg_by_title` | EPG durchsuchen |
| `get_current_and_next_broadcast` | Aktuelle und nächste Sendung |
| `get_broadcasts` | Sendungen auflisten |
| `get_broadcast_details` | Sendungsdetails |
| `get_pvr_clients` | PVR-Clients auflisten |
| `get_timers` | Timer auflisten |
| `add_timer` | Timer erstellen |
| `kodi_pvr_delete_timer` | Timer löschen |
| `toggle_timer` | Timer togglen |
| `get_recordings` | Aufnahmen auflisten |
| `get_recording_details` | Aufnahmedetails |
| `toggle_recording` | Instant-Aufnahme starten/stopp |
| `scan_channels` | Kanalsuchlauf |

## Sicherheit

- Der Server bindet standardmäßig an `127.0.0.1`. Bindet er an `0.0.0.0`, ist
  er im gesamten Netzwerk erreichbar; der Server besitzt **keine eigene
  Authentifizierung**. Secre ihn nur mit Firewall und vertrauenswürdigen
  Netzwerken ab.
- Kodi-Zugangsdaten werden ausschließlich über Umgebungsvariablen
  (`KODI_USER`, `KODI_PASSWORD`) bereitgestellt. Sie werden nie geloggt oder
  in Fehlermeldungen zurückgegeben.
- Die Kodi-JSON-RPC-Schnittstelle verwendet typischerweise HTTP Basic
  Authentication über unverschlüsseltes HTTP. In untrusted Netzwerken
  VPN oder SSH-Tunnel verwenden oder den Zugriff auf vertrauenswürdige
  Netzwerke beschränken.
- Unerwartete interne Fehler werden detailliert geloggt, an MCP-Clients aber
  nur eine allgemeine Meldung zurückgegeben; interne Details und Tracebacks
  verlassen den Server nie.

## Entwicklung

```bash
pip install -e ".[dev]"
pytest
ruff check src tests
```

## Lizenz

MIT – siehe [LICENSE](LICENSE).