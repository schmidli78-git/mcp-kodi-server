"""Logging setup: stderr console plus an optional log file.

stdout is never used for logs because with the stdio transport it carries
the MCP protocol. Credentials are never logged.
"""

import logging
import sys

from mcp_kodi.config import Config


def setup_logging(config: Config) -> logging.Logger:
    """Configure logging according to the configuration and return the logger."""
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if config.log_file:
        try:
            handlers.append(logging.FileHandler(config.log_file, encoding="utf-8"))
        except OSError as e:
            # A broken log file must not prevent the server from starting.
            print(f"Warning: log file '{config.log_file}' not writable: {e}", file=sys.stderr)

    logging.basicConfig(
        level=config.log_level,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=handlers,
        force=True,
    )
    return logging.getLogger("KodiMCPServer")
