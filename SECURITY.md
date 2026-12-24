# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 1.0.x | Yes |

## Reporting a vulnerability

Please report security vulnerabilities privately via GitHub's
[private vulnerability reporting](https://github.com/schmidli78-git/mcp-kodi-server/security/advisories/new)
or open an issue if the disclosure can be public.

## Scope and known limitations

- The server has **no authentication of its own**. It binds to `127.0.0.1`
  by default. Binding to `0.0.0.0` exposes it to the network; secure it with
  a firewall and trusted networks only.
- Kodi credentials (`KODI_USER`, `KODI_PASSWORD`) are read from environment
  variables only. They are never logged or returned in error messages.
- Kodi's JSON-RPC interface typically uses HTTP Basic authentication over
  plain HTTP, which is not encrypted. On untrusted networks use a VPN or an
  SSH tunnel.
- Unexpected internal errors are logged in detail but only a generic message
  is returned to MCP clients.