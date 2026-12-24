"""Shared test fixtures: a mocked Kodi client and a fresh server."""

import pytest

from mcp_kodi.client import KodiClient
from mcp_kodi.config import Config
from mcp_kodi.registry import create_server
from mcp_kodi.tools import register_all


def make_config(**overrides) -> Config:
    """Build a test configuration with safe defaults."""
    defaults = {
        "kodi_url": "http://localhost:8080/jsonrpc",
        "kodi_user": "",
        "kodi_password": "",
        "transport": "streamable-http",
        "host": "127.0.0.1",
        "port": 8080,
        "log_file": "",
        "log_level": "INFO",
        "request_timeout": 30.0,
        "retry_count": 3,
        "retry_delay": 0.0,
    }
    defaults.update(overrides)
    return Config(**defaults)


class MockKodiClient(KodiClient):
    """Kodi client that records calls and returns canned responses."""

    def __init__(self, responses: dict | None = None, default_result: dict | None = None):
        super().__init__(make_config())
        self.calls: list[tuple[str, dict | None]] = []
        self.responses = responses or {}
        self.default_result = default_result if default_result is not None else {}

    async def send(self, method: str, params: dict | None = None) -> dict:
        self.calls.append((method, params))
        if method in self.responses:
            return self.responses[method]
        return {"result": self.default_result}

    def call_count(self, method: str) -> int:
        return sum(1 for m, _ in self.calls if m == method)


@pytest.fixture
def mock_client():
    return MockKodiClient()


@pytest.fixture
def server(mock_client):
    """A server with all tools registered against the mock client."""
    mcp = create_server()
    register_all(mcp, mock_client)
    return mcp
