# Changelog

All notable changes to this project are documented in this file.

## [1.0.0] - 2026-12-24

### Added

- Modular package `mcp_kodi` (replaces the monolithic single-file server).
- All 57 tools registered directly via the MCP standard mechanism
  (`tools/list`); no visibility filtering.
- Central configuration with validation (`KODI_URL`, `KODI_USER`,
  `KODI_PASSWORD`, `KODI_MCP_TRANSPORT`, `KODI_MCP_HOST`, `KODI_MCP_PORT`,
  `KODI_LOG_FILE`, `KODI_LOG_LEVEL`, `KODI_REQUEST_TIMEOUT`,
  `KODI_RETRY_COUNT`, `KODI_RETRY_DELAY`).
- JSON-RPC client with retry only for connection errors (no double actions
  on timeouts), increasing request IDs, and proper client shutdown.
- Test suite (pytest) with mocked Kodi JSON-RPC communication.
- German and English documentation.
- MIT license.
- GitHub Actions CI (ruff, pytest, Python matrix, package build).

### Removed

- Video add-on tools (group `addons`, 7 tools).
- Cumination tools (group `cumination`, 6 tools).
- `KODI_TOOL_GROUPS` registration filter: all remaining tools are always
  registered.

### Changed

- Unexpected internal errors no longer leak exception details to MCP
  clients; a generic message is returned and the details are logged.
- Kodi URLs in error messages never contain credentials.