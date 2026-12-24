import json

import httpx
import pytest
from fake_shop import FakeShop
from starlette.testclient import TestClient

import server
from konzum_client import KonzumClient, Shared

KEY, OTHER_KEY, NO_TOKEN_KEY = "k" * 40, "o" * 40, "n" * 40
CALL = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
ACCEPT = {"Accept": "application/json, text/event-stream"}


@pytest.fixture(scope="module")
def shops():
    return {KEY: FakeShop(cart={1: 2}), OTHER_KEY: FakeShop(cart={2: 1})}


@pytest.fixture(scope="module")
def http(shops):
    shops[OTHER_KEY].past = []
    shared = Shared()
    clients = {key: KonzumClient("good", shop.transport, shared) for key, shop in shops.items()}
    clients[NO_TOKEN_KEY] = KonzumClient(None, FakeShop().transport, shared)
    # One client for all tests: the MCP's session manager can start only once.
    with TestClient(server.http_app(clients), base_url="https://konzum.example.com") as client:
        yield client


def call_tool(http, key: str, tool: str, **arguments) -> dict:
    resp = http.post("/mcp", headers=ACCEPT | {"Authorization": f"Bearer {key}"}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": tool, "arguments": arguments}})
    return resp.json()["result"]


def answer(http, key: str, tool: str, **arguments) -> dict:
    result = call_tool(http, key, tool, **arguments)
    assert not result.get("isError"), result
    return json.loads(result["content"][0]["text"])


def test_lists_tools_with_the_key(http):
    resp = http.post("/mcp", json=CALL, headers=ACCEPT | {"Authorization": f"Bearer {KEY}"})
    assert resp.status_code == 200
    assert len(resp.json()["result"]["tools"]) == 5


@pytest.mark.parametrize("auth", [None, "", KEY, "Bearer ", "Bearer wrong", f"Bearer {KEY}x",
                                  f"Bearer {KEY}{OTHER_KEY}"])
@pytest.mark.parametrize("path", ["/mcp", "/", f"/mcp?key={KEY}"])
def test_refuses_everyone_else(http, auth, path):
    headers = ACCEPT | ({"Authorization": auth} if auth is not None else {})
    resp: httpx.Response = http.post(path, json=CALL, headers=headers)
    assert (resp.status_code, resp.text) == (401, "Unauthorized")


def test_each_key_has_its_own_cart_and_orders(http, shops):
    def in_cart(key):
        return [item["variant_id"] for item in answer(http, key, "view_cart")["items"]]

    assert (in_cart(KEY), in_cart(OTHER_KEY)) == ([1], [2])
    assert len(answer(http, KEY, "order_history")["orders"]) == 2
    assert answer(http, OTHER_KEY, "order_history")["orders"] == []

    answer(http, OTHER_KEY, "update_cart", items=[{"variant_id": 3, "quantity": 1}])
    assert (in_cart(KEY), in_cart(OTHER_KEY)) == ([1], [2, 3])
    assert shops[KEY].writes == []


def test_shares_pages_but_not_what_was_bought(http, shops):
    def bought(key):
        items = answer(http, key, "search_items", terms=["mlijeko"])["results"][0]["items"]
        return {item["variant_id"] for item in items if "bought_before" in item}

    assert (bought(KEY), bought(OTHER_KEY), bought(NO_TOKEN_KEY)) == ({2, 3}, set(), set())
    assert sum(len(shop.calls(path="/web/search")) for shop in shops.values()) == 1


def test_a_key_without_a_token_gets_nobodys_cart(http):
    result = call_tool(http, NO_TOKEN_KEY, "view_cart")
    assert result["isError"] and "no Konzum token" in result["content"][0]["text"]


def test_reads_the_accounts():
    assert server.read_accounts({"KONZUM_MCP_KEY": KEY, "KONZUM_TOKEN": " one ",
                                 "KONZUM_MCP_KEY_2": OTHER_KEY, "KONZUM_TOKEN_2": "two",
                                 "KONZUM_MCP_KEY_WORK": NO_TOKEN_KEY, "KONZUM_TOKEN_3": "",
                                 }) == {KEY: "one", OTHER_KEY: "two", NO_TOKEN_KEY: None}


@pytest.mark.parametrize("env, problem", [
    ({}, "Set KONZUM_MCP_KEY"),
    ({"KONZUM_MCP_KEY": " ", "KONZUM_TOKEN": "one"}, "Set KONZUM_MCP_KEY"),
    ({"KONZUM_MCP_KEY": "short"}, "KONZUM_MCP_KEY has to be"),
    ({"KONZUM_MCP_KEY": KEY, "KONZUM_MCP_KEY_2": "short"}, "KONZUM_MCP_KEY_2 has to be"),
    ({"KONZUM_MCP_KEY": KEY, "KONZUM_TOKEN_2": "two"}, "KONZUM_TOKEN_2 has no KONZUM_MCP_KEY_2"),
    ({"KONZUM_MCP_KEY": KEY, "KONZUM_MCP_KEY_2": KEY}, "KONZUM_MCP_KEY_2 is the same"),
])
def test_does_not_start_with_a_mistake_in_the_settings(env, problem):
    with pytest.raises(SystemExit, match=problem) as stop:
        server.read_accounts(env)
    assert KEY not in str(stop.value)
