"""Central configuration loaded from environment variables, with validation.

Values are read by load_config() when the server starts. Invalid values
raise a clear ConfigError immediately instead of failing later on the
first request.
"""

import os
from dataclasses import dataclass
from urllib.parse import urlsplit

VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
VALID_TRANSPORTS = {"streamable-http", "stdio"}


class ConfigError(ValueError):
    """Raised when the configuration is invalid."""


def _get_str(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def _get_float(name: str, default: float, minimum: float = 0.0) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError as e:
        raise ConfigError(f"{name} must be a number, got '{raw}'.") from e
    if value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}, got {value}.")
    return value


def _get_int(name: str, default: int, minimum: int = 0) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as e:
        raise ConfigError(f"{name} must be an integer, got '{raw}'.") from e
    if value < minimum:
        raise ConfigError(f"{name} must be >= {minimum}, got {value}.")
    return value


def _validate_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ConfigError(f"KODI_URL must be an http(s) URL, got '{url}' (e.g. http://localhost:8080/jsonrpc).")
    if parts.username or parts.password:
        raise ConfigError("KODI_URL must not contain user name or password. Use KODI_USER and KODI_PASSWORD instead.")
    return url


def _validate_log_level(level: str) -> str:
    upper = level.upper()
    if upper not in VALID_LOG_LEVELS:
        raise ConfigError(f"KODI_LOG_LEVEL must be one of {sorted(VALID_LOG_LEVELS)}, got '{level}'.")
    return upper


@dataclass(frozen=True)
class Config:
    """Immutable server configuration."""

    # Kodi connection
    kodi_url: str
    kodi_user: str
    kodi_password: str

    # MCP server
    transport: str
    host: str
    port: int

    # Logging
    log_file: str
    log_level: str

    # HTTP behaviour
    request_timeout: float
    retry_count: int
    retry_delay: float

    @property
    def use_auth(self) -> bool:
        """True when Kodi authentication is configured."""
        return bool(self.kodi_user)

    @property
    def safe_url(self) -> str:
        """The Kodi URL without any credentials (for logs and error messages)."""
        parts = urlsplit(self.kodi_url)
        if parts.username or parts.password:
            host = parts.hostname or ""
            if parts.port:
                host = f"{host}:{parts.port}"
            return f"{parts.scheme}://{host}{parts.path}"
        return self.kodi_url


def load_config() -> Config:
    """Read and validate the configuration from environment variables."""
    kodi_url = _validate_url(_get_str("KODI_URL", "http://localhost:8080/jsonrpc"))
    kodi_user = _get_str("KODI_USER", "")
    kodi_password = _get_str("KODI_PASSWORD", "")

    transport = _get_str("KODI_MCP_TRANSPORT", "streamable-http").strip().lower()
    if transport not in VALID_TRANSPORTS:
        raise ConfigError(f"KODI_MCP_TRANSPORT must be one of {sorted(VALID_TRANSPORTS)}, got '{transport}'.")

    host = _get_str("KODI_MCP_HOST", "127.0.0.1").strip()
    if not host:
        raise ConfigError("KODI_MCP_HOST must not be empty.")

    port = _get_int("KODI_MCP_PORT", 8080, minimum=1)
    if port > 65535:
        raise ConfigError(f"KODI_MCP_PORT must be <= 65535, got {port}.")

    log_level = _validate_log_level(_get_str("KODI_LOG_LEVEL", "INFO"))
    log_file = _get_str("KODI_LOG_FILE", "")

    request_timeout = _get_float("KODI_REQUEST_TIMEOUT", 30.0, minimum=0.1)
    retry_count = _get_int("KODI_RETRY_COUNT", 3, minimum=1)
    retry_delay = _get_float("KODI_RETRY_DELAY", 1.0, minimum=0.0)

    return Config(
        kodi_url=kodi_url,
        kodi_user=kodi_user,
        kodi_password=kodi_password,
        transport=transport,
        host=host,
        port=port,
        log_file=log_file,
        log_level=log_level,
        request_timeout=request_timeout,
        retry_count=retry_count,
        retry_delay=retry_delay,
    )
