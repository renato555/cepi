import httpx
import pytest
from starlette.testclient import TestClient

import server

KEY = "k" * 40
CALL = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
ACCEPT = {"Accept": "application/json, text/event-stream"}


@pytest.fixture(scope="module")
def http():
    with TestClient(server.http_app(KEY), base_url="https://konzum.example.com") as client:
        yield client


def test_lists_tools_with_the_key(http):
    resp = http.post("/mcp", json=CALL, headers=ACCEPT | {"Authorization": f"Bearer {KEY}"})
    assert resp.status_code == 200
    assert len(resp.json()["result"]["tools"]) == 5


@pytest.mark.parametrize("auth", [None, "", KEY, "Bearer ", "Bearer wrong", f"Bearer {KEY}x"])
@pytest.mark.parametrize("path", ["/mcp", "/", f"/mcp?key={KEY}"])
def test_refuses_everyone_else(http, auth, path):
    headers = ACCEPT | ({"Authorization": auth} if auth is not None else {})
    resp: httpx.Response = http.post(path, json=CALL, headers=headers)
    assert (resp.status_code, resp.text) == (401, "Unauthorized")


@pytest.mark.parametrize("key", ["", "short"])
def test_does_not_start_without_a_real_key(key):
    with pytest.raises(SystemExit, match="KONZUM_MCP_KEY"):
        server.http_app(key)
