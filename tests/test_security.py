"""Tests for logging and security: no credentials in logs or error messages."""

import logging

import pytest
from conftest import make_config

from mcp_kodi.errors import UserError
from mcp_kodi.logging_setup import setup_logging
from mcp_kodi.models import GenericResponse
from mcp_kodi.registry import kodi_tool


def test_setup_logging_creates_logger(tmp_path):
    cfg = make_config(log_file=str(tmp_path / "test.log"), log_level="INFO")
    logger = setup_logging(cfg)
    assert logger.name == "KodiMCPServer"
    logger.info("test message")
    for handler in logger.handlers:
        handler.flush()
    content = (tmp_path / "test.log").read_text()
    assert "test message" in content


def test_setup_logging_broken_file_does_not_crash(tmp_path):
    cfg = make_config(log_file="/nonexistent/dir/x.log")
    # Must not raise; falls back to console only.
    logger = setup_logging(cfg)
    assert logger is not None


def test_no_credentials_in_log_output(caplog):
    cfg = make_config(kodi_user="user", kodi_password="supersecret")
    setup_logging(cfg)
    with caplog.at_level(logging.INFO):
        logging.getLogger("KodiMCPServer").info("Kodi: %s", cfg.safe_url)
    text = caplog.text
    assert "supersecret" not in text
    assert "user" not in text.split("Kodi:")[0]


@pytest.mark.asyncio
async def test_user_error_message_passed_through():
    """UserError messages are returned to the client as-is (they are model-friendly)."""
    from mcp_kodi.registry import create_server

    mcp = create_server()

    @kodi_tool(mcp, "core")
    async def broken() -> GenericResponse:
        raise UserError("Nothing is playing.")

    res = await broken()
    assert res.message == "Nothing is playing."


@pytest.mark.asyncio
async def test_internal_error_not_leaked(caplog):
    """Unexpected exceptions must not leak internal details to the client.

    Runs the real registered-tool code path: a tool that raises an exception
    with confidential information is called through the kodi_tool wrapper,
    and the returned message must not contain the internal details.
    """
    from mcp_kodi.registry import create_server

    mcp = create_server()

    @kodi_tool(mcp, "core")
    async def broken() -> GenericResponse:
        raise RuntimeError("internal detail with secret token xyz and password hunter2")

    with caplog.at_level(logging.ERROR):
        res = await broken()

    # The client only gets a generic message
    assert not res.success
    assert "secret" not in res.message
    assert "xyz" not in res.message
    assert "hunter2" not in res.message
    assert "internal detail" not in res.message
    assert "Traceback" not in res.message

    # The details are logged server-side instead
    assert "secret token xyz" in caplog.text
    assert "hunter2" in caplog.text


@pytest.mark.asyncio
async def test_internal_error_not_leaked_via_mcp_dispatcher(caplog):
    """The full MCP call path: a registered tool is invoked through the
    MCP dispatcher (call_tool), and the client only receives a generic,
    non-sensitive error message.

    This covers the actual MCP tool-call path, not just the internal
    wrapper function.
    """
    from mcp_kodi.registry import create_server

    mcp = create_server()

    @kodi_tool(mcp, "core")
    async def broken() -> GenericResponse:
        raise RuntimeError("internal detail with secret token xyz and password hunter2")

    with caplog.at_level(logging.ERROR):
        result = await mcp.call_tool("broken", {})

    # The MCP client receives a generic message via the structured content
    structured = result.structured_content
    assert structured is not None
    assert structured["success"] is False
    message = structured["message"]
    assert "secret" not in message
    assert "xyz" not in message
    assert "hunter2" not in message
    assert "internal detail" not in message
    assert "Traceback" not in message
    # No connection information leaks either
    assert "http://" not in message
    assert "localhost" not in message

    # The internal cause is logged server-side
    assert "secret token xyz" in caplog.text
    assert "hunter2" in caplog.text
