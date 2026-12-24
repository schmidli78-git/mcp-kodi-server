"""Tests for configuration loading and validation."""

import pytest

from mcp_kodi.config import ConfigError, load_config


def set_env(monkeypatch, **values):
    for k, v in values.items():
        if v is None:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, v)


def test_defaults(monkeypatch):
    set_env(
        monkeypatch,
        KODI_URL=None,
        KODI_USER=None,
        KODI_PASSWORD=None,
        KODI_MCP_TRANSPORT=None,
        KODI_MCP_HOST=None,
        KODI_MCP_PORT=None,
        KODI_LOG_FILE=None,
        KODI_LOG_LEVEL=None,
        KODI_REQUEST_TIMEOUT=None,
        KODI_RETRY_COUNT=None,
        KODI_RETRY_DELAY=None,
    )
    cfg = load_config()
    assert cfg.kodi_url == "http://localhost:8080/jsonrpc"
    assert cfg.host == "127.0.0.1"
    assert cfg.port == 8080
    assert cfg.transport == "streamable-http"
    assert cfg.log_level == "INFO"
    assert cfg.request_timeout == 30.0
    assert cfg.retry_count == 3
    assert cfg.retry_delay == 1.0
    assert not cfg.use_auth


def test_env_values(monkeypatch):
    set_env(
        monkeypatch,
        KODI_URL="http://kodi:9090/jsonrpc",
        KODI_USER="user",
        KODI_PASSWORD="pass",
        KODI_MCP_TRANSPORT="stdio",
        KODI_MCP_HOST="0.0.0.0",
        KODI_MCP_PORT="9000",
        KODI_LOG_LEVEL="DEBUG",
        KODI_REQUEST_TIMEOUT="10",
        KODI_RETRY_COUNT="5",
        KODI_RETRY_DELAY="2.5",
    )
    cfg = load_config()
    assert cfg.kodi_url == "http://kodi:9090/jsonrpc"
    assert cfg.use_auth
    assert cfg.transport == "stdio"
    assert cfg.host == "0.0.0.0"
    assert cfg.port == 9000
    assert cfg.log_level == "DEBUG"
    assert cfg.request_timeout == 10.0
    assert cfg.retry_count == 5
    assert cfg.retry_delay == 2.5


def test_invalid_url(monkeypatch):
    set_env(monkeypatch, KODI_URL="not-a-url")
    with pytest.raises(ConfigError, match="http"):
        load_config()


def test_url_with_credentials_rejected(monkeypatch):
    set_env(monkeypatch, KODI_URL="http://user:pass@localhost:8080/jsonrpc")
    with pytest.raises(ConfigError, match="must not contain"):
        load_config()


def test_invalid_port(monkeypatch):
    set_env(monkeypatch, KODI_MCP_PORT="abc")
    with pytest.raises(ConfigError, match="integer"):
        load_config()


def test_negative_retry_count(monkeypatch):
    set_env(monkeypatch, KODI_RETRY_COUNT="-1")
    with pytest.raises(ConfigError, match=">= 1"):
        load_config()


def test_invalid_log_level(monkeypatch):
    set_env(monkeypatch, KODI_LOG_LEVEL="VERBOSE")
    with pytest.raises(ConfigError, match="KODI_LOG_LEVEL"):
        load_config()


def test_invalid_transport(monkeypatch):
    set_env(monkeypatch, KODI_MCP_TRANSPORT="carrier-pigeon")
    with pytest.raises(ConfigError, match="KODI_MCP_TRANSPORT"):
        load_config()


def test_invalid_timeout(monkeypatch):
    set_env(monkeypatch, KODI_REQUEST_TIMEOUT="fast")
    with pytest.raises(ConfigError, match="number"):
        load_config()


def test_safe_url_strips_nothing_when_clean(monkeypatch):
    set_env(monkeypatch, KODI_URL="http://localhost:8080/jsonrpc")
    cfg = load_config()
    assert cfg.safe_url == cfg.kodi_url
