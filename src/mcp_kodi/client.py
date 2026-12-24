"""Kodi JSON-RPC client.

Sends JSON-RPC requests over HTTP to Kodi. Retries happen only when the
request never reached Kodi (connection errors, HTTP 503). Timeouts after
sending are not retried, otherwise commands like PlayPause would run twice.
"""

import asyncio
import itertools
import logging

import httpx

from mcp_kodi.config import Config
from mcp_kodi.errors import KodiError

logger = logging.getLogger("KodiMCPServer")

# JSON-RPC request IDs are counted up so parallel requests stay distinguishable.
_request_ids = itertools.count(1)


class KodiClient:
    """Async JSON-RPC client for Kodi, with one shared HTTP connection."""

    def __init__(self, config: Config) -> None:
        self._config = config
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            auth = None
            if self._config.use_auth:
                auth = httpx.BasicAuth(self._config.kodi_user, self._config.kodi_password)
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._config.request_timeout, connect=10.0),
                auth=auth,
                headers={"Content-Type": "application/json"},
            )
        return self._client

    async def close(self) -> None:
        """Close the underlying HTTP connection."""
        if self._client is not None and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def send(self, method: str, params: dict | None = None) -> dict:
        """Send a JSON-RPC request to Kodi and return the response dict.

        Retries only if the request never reached Kodi (connection errors,
        HTTP 503). Timeouts after sending are not retried, otherwise
        commands like PlayPause would run twice.
        """
        config = self._config
        payload: dict = {"jsonrpc": "2.0", "method": method, "id": next(_request_ids)}
        if params:
            payload["params"] = params

        last_error: Exception | None = None
        for attempt in range(1, config.retry_count + 1):
            try:
                response = await self._get_client().post(config.kodi_url, json=payload)
                if response.status_code == 503:
                    raise httpx.ConnectError("Kodi returned 503 (not ready)")
                response.raise_for_status()
                data = response.json()
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                last_error = e
                logger.warning("Connection error on attempt %d/%d: %s", attempt, config.retry_count, e)
                if attempt < config.retry_count:
                    await asyncio.sleep(config.retry_delay * attempt)  # linear backoff
                continue
            except httpx.HTTPStatusError as e:
                hint = " (check KODI_USER/KODI_PASSWORD)" if e.response.status_code == 401 else ""
                raise KodiError(f"Kodi answered with HTTP {e.response.status_code}{hint}.") from e
            except httpx.TimeoutException as e:
                raise KodiError(f"Timeout while calling '{method}'.") from e
            except ValueError as e:
                raise KodiError(f"Kodi returned invalid JSON for '{method}'.") from e

            if not isinstance(data, dict):
                raise KodiError(f"Unexpected response from Kodi for '{method}'.")
            if data.get("error"):
                err = data["error"]
                logger.error("Kodi error for %s %r: %r", method, params, err)
                raise KodiError(f"Kodi error {err.get('code')}: {err.get('message')} (method {method})")
            return data

        raise KodiError(
            f"Could not connect to Kodi ({config.safe_url}) after {config.retry_count} attempts: {last_error}"
        )


# The shared client is created once at startup and reused by all tools.
_client: KodiClient | None = None


def init_client(config: Config) -> KodiClient:
    """Create and store the shared Kodi client."""
    global _client
    _client = KodiClient(config)
    return _client


def get_client() -> KodiClient:
    """Return the shared Kodi client (must be initialised first)."""
    if _client is None:
        raise RuntimeError("Kodi client is not initialised. Call init_client() first.")
    return _client


async def close_client() -> None:
    """Close the shared client on shutdown."""
    global _client
    if _client is not None:
        await _client.close()
        _client = None
