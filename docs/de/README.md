# Dokumentation

Dieses Verzeichnis enthält die Dokumentation auf Deutsch (`de/`) und Englisch
(`en/`). Die Inhalte beider Sprachen sind identisch.

## Inhalt

- `de/` – Deutsche Dokumentation
- `en/` – Englische Dokumentation

Die Hauptdokumentation (Installation, Konfiguration, Tool-Übersicht,
Sicherheit) befindet sich im Projektstamm:

- `README.md` (Deutsch)
- `README.en.md` (Englisch)

## Tool-Übersicht

Alle 57 Tools werden direkt über den MCP-Standardmechanismus (`tools/list`)
registriert. Die folgenden Gruppen dienen nur der Dokumentation und steuern
keine Registrierung.

### Gruppen

| Gruppe | Tools | Bereich |
|---|---:|---|
| core | 30 | Navigation, Wiedergabe, Filme, Serien, Benachrichtigungen, Bibliotheksscan |
| volume | 3 | Kodi's eigene Lautstärke |
| music | 2 | Musik-Wiedergabe in Kodi |
| pvr | 22 | Live-TV, EPG, Timer, Aufnahmen |

### Zusammengesetzte Tools

Die zusammengesetzten Tools fassen einen typischen mehrstufigen Ablauf in
einem einzigen MCP-Aufruf zusammen. Bei mehrdeutigen Treffern geben sie
Kandidaten zurück, statt zu raten.

| Tool | Ersetzt |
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
