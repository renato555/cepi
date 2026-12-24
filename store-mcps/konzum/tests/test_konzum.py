import asyncio
import json

import httpx
import pytest
from mcp.server.fastmcp.exceptions import ToolError

import konzum_client
import server
from fake_shop import FakeShop
from konzum_client import KonzumClient, RateLimiter, _step_count

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def use(monkeypatch):
    """use(shop) points the server at a fake shop and returns a tool caller."""
    def setup(shop: FakeShop, token: str | None = "good"):
        client = KonzumClient(token, transport=shop.transport)
        monkeypatch.setattr(server, "client", lambda: client)

        async def call(tool: str, **args) -> dict:
            return json.loads((await server.mcp.call_tool(tool, args))[0].text)
        return call
    return setup


def basket(*pairs) -> list[dict]:
    return [{"variant_id": v, "quantity": q} for v, q in pairs]


# -- The tool set -------------------------------------------------------------

async def test_five_tools_and_only_update_cart_writes():
    tools = {t.name: t for t in await server.mcp.list_tools()}
    assert set(tools) == {"search_items", "browse_sales", "view_cart", "update_cart",
                          "order_history"}
    assert [n for n, t in tools.items() if not t.annotations.readOnlyHint] == ["update_cart"]


# -- Search and sales -----------------------------------------------------------

async def test_search_puts_past_purchases_first(use):
    out = await use(FakeShop())("search_items", terms=["paprika", "mlijeko"], limit=2)
    first = out["results"][0]
    assert [r["term"] for r in out["results"]] == ["paprika", "mlijeko"]
    assert [i["variant_id"] for i in first["items"]] == [3, 2]  # latest on top
    assert first["items"][0]["bought_before"] == {"times": 2, "last": "2026-09-01"}
    assert first["more"] is True


async def test_product_fields(use):
    out = await use(FakeShop(), token=None)("search_items", terms=["x1"])
    pepper, milk, chicken = out["results"][0]["items"]
    assert pepper == {"variant_id": 1, "name": "Paprika crvena", "price": "4,29 €",
                      "unit": "kg", "quantity_step": 0.5}
    assert milk["unit_price"] == "0,94 €/l"
    assert chicken == {"variant_id": 3, "name": "Pileći file 500 g", "price": "4,99 €",
                       "unit": "kom", "unit_price": "9,98 €/kg", "deal": "AKCIJA -25%",
                       "multiplus_discount": "-20%", "lowest_price_30d": "6,35 €/kom",
                       "valid_until": "27.12.2026"}


async def test_marks_what_the_page_says_is_sold_out(use):
    out = await use(FakeShop(search=[2, 5]), token=None)("search_items", terms=["x1"])
    assert [i.get("unavailable") for i in out["results"][0]["items"]] == [None, True]


async def test_search_survives_a_bad_token(use):
    out = await use(FakeShop(), token="bad")("search_items", terms=["mlijeko"])
    assert len(out["results"][0]["items"]) == 3
    assert "rejected this account's token" in out["note"]


async def test_search_reports_the_bot_check(use):
    shop = FakeShop()
    shop.transport = httpx.MockTransport(lambda r: httpx.Response(202))
    out = await use(shop, token=None)("search_items", terms=["mlijeko"])
    assert "HTTP 202" in out["results"][0]["error"]


async def test_repeated_search_is_cached(use):
    shop = FakeShop()
    call = use(shop)
    await call("search_items", terms=["mlijeko"])
    before = len(shop.requests)
    await call("search_items", terms=["mlijeko"], limit=1)
    assert len(shop.requests) == before


async def test_sales(use):
    shop = FakeShop()
    call = use(shop)
    front = await call("browse_sales")
    assert front["categories"] == ["Meso i riba", "Pića"]
    assert front["items"][0]["bought_before"]["times"] == 2
    meat = await call("browse_sales", category="meso i riba")
    assert "categories" not in meat
    assert shop.calls(path="posebne-ponude")[-1].url.params["filters[Kategorije][]"] == "10"
    assert len(shop.calls(path="posebne-ponude")) == 2
    assert (await call("browse_sales", category="nope"))["categories"]


# -- Cart -----------------------------------------------------------------------

async def test_view_cart_never_creates_one(use):
    shop = FakeShop(cart=None)
    cart = await use(shop)("view_cart")
    assert cart == {"total": "0,00 €", "items": [],
                    "checkout_url": "https://www.konzum.hr/web/cart"}
    assert shop.writes == []


async def test_view_cart_in_real_units(use):
    cart = await use(FakeShop(cart={1: 3}))("view_cart")
    assert cart["items"][0]["quantity"] == 1.5


async def test_update_cart_does_everything_in_one_call(use):
    shop = FakeShop(cart={2: 4, 3: 1})
    out = await use(shop)("update_cart", items=basket((1, 1.4), (2, 6), (3, 0)))
    assert [(r["variant_id"], r["status"], r["quantity"]) for r in out["results"]] == [
        (1, "added", 1.5), (2, "updated", 6), (3, "removed", 0)]
    assert shop.cart == {1: 3, 2: 6}
    assert out["cart"]["checkout_url"].endswith("/web/cart")


async def test_update_cart_creates_a_cart_only_to_add(use):
    shop = FakeShop(cart=None)
    call = use(shop)
    out = await call("update_cart", items=basket((2, 0)))
    assert out["results"][0]["status"] == "not_in_cart"
    assert shop.writes == []
    await call("update_cart", items=basket((2, 1)))
    assert shop.cart == {2: 1}


async def test_unchanged_quantity_sends_nothing(use):
    shop = FakeShop(cart={2: 4})
    out = await use(shop)("update_cart", items=basket((2, 4)))
    assert out["results"][0]["status"] == "unchanged"
    assert shop.writes == []


@pytest.mark.parametrize("items", [
    [],
    basket((2, 1), (999, 1)),              # unknown product
    basket((2, 1), (2, 3)),                # listed twice
    basket((2, 1), (3, -1)),
    basket((2, 1), (3, float("nan"))),
    [{"variant_id": 2, "quantity": 1}, {"variant_id": 3}],
])
async def test_invalid_list_changes_nothing(use, items):
    shop = FakeShop(cart={})
    with pytest.raises(ToolError):
        await use(shop)("update_cart", items=items)
    assert shop.writes == []


async def test_out_of_stock_does_not_stop_the_rest(use):
    shop = FakeShop(cart={})
    out = await use(shop)("update_cart", items=basket((4, 0.5), (2, 1)))
    garlic, milk = out["results"]
    assert (garlic["status"], garlic["quantity"]) == ("error", 0)
    assert "nije dostupna" in garlic["detail"]
    assert milk["status"] == "added"


async def test_silently_ignored_change_is_an_error(use):
    shop = FakeShop(cart={2: 1})
    shop.ignore_writes = True
    out = await use(shop)("update_cart", items=basket((2, 5)))
    assert (out["results"][0]["status"], out["results"][0]["quantity"]) == ("error", 1)


async def test_missing_and_rejected_token(use):
    with pytest.raises(ToolError, match="has no Konzum token"):
        await use(FakeShop(), token=None)("view_cart")
    with pytest.raises(ToolError, match="rejected") as err:
        await use(FakeShop(), token="secret-value")("view_cart")
    assert "secret-value" not in str(err.value)


@pytest.mark.parametrize("wanted, step, count", [
    (0, 0.5, 0), (0.1, 0.5, 1), (0.6, 0.25, 2), (1.25, 0.5, 3), (0.3, 0.1, 3), (2, 1, 2)])
def test_rounding_to_steps(wanted, step, count):
    assert _step_count(wanted, step) == count


# -- History --------------------------------------------------------------------

async def test_order_history(use):
    call = use(FakeShop())
    plain = await call("order_history")
    assert [o["order_number"] for o in plain["orders"]] == ["R2", "R1"]  # the cart is left out
    assert "items" not in plain["orders"][0]
    full = await call("order_history", limit=1, include_items=True)
    assert full["orders"][0]["items"][0]["variant_id"] == 3


# -- Being gentle ------------------------------------------------------------------

async def test_at_most_three_requests_at_once(use):
    shop, running, peak = FakeShop(), 0, 0

    async def slow(request):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.01)
        running -= 1
        return shop.handle(request)

    shop.transport = httpx.MockTransport(slow)
    await use(shop, token=None)("search_items", terms=[f"term {i}" for i in range(8)])
    assert peak == konzum_client.MAX_CONCURRENT


async def test_rate_limiter_waits():
    limiter, loop = RateLimiter(2, period=0.1), asyncio.get_running_loop()
    start = loop.time()
    for _ in range(3):
        await limiter.wait()
    assert loop.time() - start >= 0.09
