"""Tests for the JSON-RPC client: success, errors, retries, no double actions."""

import httpx
import pytest

from mcp_kodi.client import KodiClient
from mcp_kodi.errors import KodiError
from tests.conftest import make_config


def make_client(responses: list, **config_overrides) -> KodiClient:
    """Build a client whose post() returns the given responses in order."""
    client = KodiClient(make_config(**config_overrides))
    calls = []

    async def fake_post(request):
        calls.append((str(request.url), request))
        item = responses[min(len(calls) - 1, len(responses) - 1)]
        if isinstance(item, Exception):
            raise item
        return item

    client._client = httpx.AsyncClient(transport=httpx.MockTransport(fake_post))
    client._calls = calls
    return client


def response(status=200, json_data=None):
    return httpx.Response(status, json=json_data if json_data is not None else {"result": {}})


@pytest.mark.asyncio
async def test_successful_call():
    client = make_client([response(json_data={"result": {"ok": True}})])
    res = await client.send("Player.GetActivePlayers")
    assert res == {"result": {"ok": True}}
    assert len(client._calls) == 1


@pytest.mark.asyncio
async def test_json_rpc_payload_structure():
    client = make_client([response()])
    await client.send("Player.Open", {"item": {"movieid": 1}})
    import json as _json

    url, request = client._calls[0]
    payload = _json.loads(request.content)
    assert payload["jsonrpc"] == "2.0"
    assert payload["method"] == "Player.Open"
    assert payload["params"] == {"item": {"movieid": 1}}
    assert isinstance(payload["id"], int)


@pytest.mark.asyncio
async def test_request_ids_increase():
    client = make_client([response(), response(), response()])
    await client.send("A")
    await client.send("B")
    await client.send("C")
    import json as _json

    ids = [_json.loads(req.content)["id"] for _, req in client._calls]
    assert ids == sorted(ids)
    assert len(set(ids)) == 3


@pytest.mark.asyncio
async def test_connection_error_retries():
    client = make_client(
        [httpx.ConnectError("down"), response(json_data={"result": {}})], retry_count=3, retry_delay=0.0
    )
    res = await client.send("Player.GetActivePlayers")
    assert res == {"result": {}}
    assert len(client._calls) == 2  # one failure, one success


@pytest.mark.asyncio
async def test_connection_error_exhausts_retries():
    client = make_client([httpx.ConnectError("down")], retry_count=2, retry_delay=0.0)
    with pytest.raises(KodiError, match="Could not connect"):
        await client.send("Player.GetActivePlayers")
    assert len(client._calls) == 2


@pytest.mark.asyncio
async def test_http_503_is_not_retried():
    """HTTP 503 is a received response; Kodi may have processed the request,
    so it must not be retried (a write action could run twice)."""
    client = make_client([response(503)], retry_count=3, retry_delay=0.0)
    with pytest.raises(KodiError, match="HTTP 503"):
        await client.send("Player.GetActivePlayers")
    assert len(client._calls) == 1  # exactly one attempt, no retry


@pytest.mark.asyncio
async def test_http_401_not_retried():
    client = make_client([response(401)], retry_count=3, retry_delay=0.0)
    with pytest.raises(KodiError, match="HTTP 401"):
        await client.send("Player.GetActivePlayers")
    assert len(client._calls) == 1  # no retry on auth errors


@pytest.mark.asyncio
async def test_http_503_hint_for_401():
    client = make_client([response(401)], retry_count=1, retry_delay=0.0)
    with pytest.raises(KodiError, match="check KODI_USER/KODI_PASSWORD"):
        await client.send("X")


@pytest.mark.asyncio
async def test_timeout_not_retried():
    """A timeout after sending must not be retried (PlayPause would run twice)."""
    client = make_client([httpx.ReadTimeout("slow")], retry_count=3, retry_delay=0.0)
    with pytest.raises(KodiError, match="Timeout"):
        await client.send("Player.PlayPause")
    assert len(client._calls) == 1  # exactly one attempt


@pytest.mark.asyncio
async def test_invalid_json():
    async def fake_post(request):
        return httpx.Response(200, text="not json")

    client = KodiClient(make_config())
    client._client = httpx.AsyncClient(transport=httpx.MockTransport(fake_post))
    with pytest.raises(KodiError, match="invalid JSON"):
        await client.send("X")


@pytest.mark.asyncio
async def test_kodi_error_response():
    client = make_client([response(json_data={"error": {"code": -32602, "message": "Invalid params"}})])
    with pytest.raises(KodiError, match="Invalid params"):
        await client.send("X")


@pytest.mark.asyncio
async def test_non_dict_response():
    async def fake_post(request):
        return httpx.Response(200, json=[1, 2, 3])

    client = KodiClient(make_config())
    client._client = httpx.AsyncClient(transport=httpx.MockTransport(fake_post))
    with pytest.raises(KodiError, match="Unexpected response"):
        await client.send("X")


@pytest.mark.asyncio
async def test_error_message_does_not_leak_credentials():
    """The Kodi URL in error messages must not contain credentials."""
    client = make_client(
        [httpx.ConnectError("down")],
        kodi_url="http://user:secret@localhost:8080/jsonrpc",
        retry_count=1,
        retry_delay=0.0,
    )
    with pytest.raises(KodiError) as exc_info:
        await client.send("X")
    assert "secret" not in str(exc_info.value)


@pytest.mark.asyncio
async def test_close_client():
    client = make_client([response()])
    await client.send("X")
    await client.close()
    assert client._client is None or client._client.is_closed
