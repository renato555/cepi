import json

import pytest
from mcp.server.fastmcp.exceptions import ToolError

import server
from fake_shop import FakeShop
from tommy_client import TommyClient, round_amount

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def use(monkeypatch):
    """use(shop) points the server at a fake shop and returns a tool caller."""
    def setup(shop: FakeShop, token: str | None = "good", store: str | None = "s-zagreb"):
        client = TommyClient(token, store, transport=shop.transport)
        monkeypatch.setattr(server, "client", lambda: client)

        async def call(tool: str, **args) -> dict:
            return json.loads((await server.mcp.call_tool(tool, args))[0].text)
        return call
    return setup


def basket(*pairs) -> list[dict]:
    return [{"code": c, "quantity": q} for c, q in pairs]


def sent(request) -> dict:
    return json.loads(request.content)


# -- The tool set -------------------------------------------------------------

async def test_five_tools_and_only_update_cart_writes():
    tools = {t.name: t for t in await server.mcp.list_tools()}
    assert set(tools) == {"search_items", "browse_sales", "view_cart", "update_cart",
                          "order_history"}
    assert [n for n, t in tools.items() if not t.annotations.readOnlyHint] == ["update_cart"]


# -- Search and sales -----------------------------------------------------------

async def test_product_fields(use):
    shop = FakeShop(search=["100", "200", "300", "400"])
    out = await use(shop, token=None)("search_items", terms=["x1"])
    milk, banana, chicken, gone = out["results"][0]["items"]
    assert out["store"] == "Tommy Zagreb" and "note" not in out
    assert milk == {"code": "100", "name": "Mlijeko 1 L", "brand": "Fake", "price": "1,29 €",
                    "unit": "kom", "unit_price": "1,29 €/l"}
    assert banana == {"code": "200", "name": "Banana", "brand": "Fake", "price": "1,45 €",
                      "unit": "kg", "quantity_step": 0.5}
    assert chicken == {"code": "300", "name": "Pileći file 400 g", "brand": "Fake",
                       "price": "5,29 €", "unit": "kom", "unit_price": "13,23 €/kg",
                       "deal": "-24 %", "old_price": "6,99 €", "lowest_price_30d": "6,99 €",
                       "valid_until": "2026-12-24"}
    assert gone["unavailable"] is True
    assert out["results"][0]["more"] is True
    assert shop.calls("GET", "search")[0].url.params["channelCode"] == "s-zagreb"


async def test_search_uses_the_carts_store(use):
    shop = FakeShop(cart={}, cart_store="s-split")
    out = await use(shop)("search_items", terms=["mlijeko"])
    assert out["store"] == "Tommy Split"
    assert shop.calls("GET", "search")[0].url.params["channelCode"] == "s-split"


async def test_search_without_any_store_says_so(use):
    shop = FakeShop()
    out = await use(shop, token=None, store=None)("search_items", terms=["mlijeko"])
    assert "No store chosen" in out["note"] and "store" not in out
    assert "channelCode" not in shop.calls("GET", "search")[0].url.params


async def test_search_puts_past_purchases_first(use):
    out = await use(FakeShop())("search_items", terms=["x1", "x2"], limit=2)
    first = out["results"][0]
    assert [r["term"] for r in out["results"]] == ["x1", "x2"]
    assert [i["code"] for i in first["items"]] == ["300", "100"]  # latest purchase on top
    assert first["items"][0]["bought_before"] == {"times": 2, "last": "2026-09-01"}


async def test_search_survives_a_bad_token(use):
    out = await use(FakeShop(), token="bad")("search_items", terms=["mlijeko"])
    assert len(out["results"][0]["items"]) == 3
    assert "rejected this server's refresh token" in out["note"]


async def test_browse_sales_by_category(use):
    call = use(FakeShop(), token=None)
    listing = await call("browse_sales")
    assert listing == {"categories": ["Meso", "Mliječni proizvodi i jaja", "Voće i povrće"]}

    out = await call("browse_sales", category="meso", limit=1)
    assert out["category"] == "Meso" and out["store"] == "Tommy Zagreb"
    assert [i["code"] for i in out["items"]] == ["300"]  # biggest discount first
    assert out["more"] is True
    page2 = await call("browse_sales", category="Meso", page=2, limit=1)
    assert [i["code"] for i in page2["items"]] == ["310"] and page2["more"] is True

    sub = await call("browse_sales", category="Piletina i puretina")
    assert [i["code"] for i in sub["items"]] == ["300", "310", "330"]  # unavailable last

    unknown = await call("browse_sales", category="Kruh")
    assert "No category named" in unknown["error"] and "Meso" in unknown["categories"]


# -- Cart -------------------------------------------------------------------------

async def test_update_cart_starts_a_pickup_cart_at_the_default_store(use):
    shop = FakeShop()
    out = await use(shop)("update_cart", items=basket(("100", 2), ("200", 1.2)))

    create = shop.calls("POST", "orders")[0]
    assert create.url.params["channelCode"] == "s-zagreb"
    assert sent(create) == {"shippingMethodCode": "preuzimanje-u-poslovnici",
                            "collectionLocationCode": "L-ZG"}
    assert create.headers["Content-Type"] == "application/ld+json"
    adds = shop.calls("PATCH", "orders/CART/items")
    assert [sent(r) for r in adds] == [
        {"productVariantCode": "100", "quantity": 2},
        {"productVariantCode": "200", "quantity": 1, "weight": 1.0}]  # 0.5 kg steps
    assert {r.headers["Content-Type"] for r in adds} == {"application/merge-patch+json"}

    assert out["results"] == [{"code": "100", "quantity": 2, "status": "added"},
                              {"code": "200", "quantity": 1.0, "status": "added"}]
    cart = out["cart"]
    assert cart["store"] == "Tommy Zagreb" and cart["pickup_or_delivery"] == "pickup"
    assert cart["packaging_fee"] == "0,50 €" and cart["total"] == "4,53 €"
    assert cart["checkout_url"].endswith("/placanje/prvi-korak")
    assert [(i["code"], i["quantity"], i["unit"]) for i in cart["items"]] == [
        ("100", 2, "kom"), ("200", 1.0, "kg")]


async def test_no_cart_and_no_default_store_changes_nothing(use):
    shop = FakeShop()
    with pytest.raises(ToolError, match="no cart yet"):
        await use(shop, store=None)("update_cart", items=basket(("100", 1)))
    assert shop.writes == []


async def test_unknown_product_changes_nothing(use):
    shop = FakeShop(cart={"100": 1})
    with pytest.raises(ToolError, match="Could not look up product code 999"):
        await use(shop)("update_cart", items=basket(("100", 3), ("999", 1)))
    assert shop.writes == []


async def test_update_remove_and_unchanged(use):
    shop = FakeShop(cart={"100": 2, "200": 1.5})
    out = await use(shop)("update_cart", items=basket(
        ("100", 3), ("200", 1.5), ("300", 0)))
    assert [r["status"] for r in out["results"]] == ["updated", "unchanged", "not_in_cart"]
    assert [r.url.path.rsplit("/", 1)[1] for r in shop.writes] == ["1000"]

    out = await use(shop)("update_cart", items=basket(("200", 0)))
    assert out["results"] == [{"code": "200", "quantity": 0, "status": "removed"}]
    assert shop.cart == {"100": 3}


async def test_unavailable_product_is_reported_not_sent(use):
    shop = FakeShop(cart={})
    out = await use(shop)("update_cart", items=basket(("400", 1), ("100", 1)))
    assert out["results"][0] == {"code": "400", "quantity": 0, "status": "error",
                                 "detail": "not available at this store"}
    assert out["results"][1]["status"] == "added"
    assert [sent(r)["productVariantCode"] for r in shop.writes] == ["100"]


async def test_refused_change_does_not_stop_the_rest(use):
    shop = FakeShop(cart={})
    shop.refuse = {"100"}
    out = await use(shop)("update_cart", items=basket(("100", 1), ("300", 2)))
    assert out["results"][0] == {"code": "100", "quantity": 0, "status": "error",
                                 "detail": "HTTP 400 Proizvod nije dostupan"}
    assert out["results"][1] == {"code": "300", "quantity": 2, "status": "added"}


async def test_change_that_did_not_stick(use):
    shop = FakeShop(cart={"100": 1})
    shop.ignore_writes = True
    out = await use(shop)("update_cart", items=basket(("100", 4)))
    assert out["results"][0]["status"] == "error"
    assert out["results"][0]["quantity"] == 1


async def test_duplicate_codes_change_nothing(use):
    shop = FakeShop(cart={})
    with pytest.raises(ToolError, match="more than once"):
        await use(shop)("update_cart", items=basket(("100", 1), ("100", 2)))
    assert shop.writes == []


async def test_view_cart_without_a_cart(use):
    out = await use(FakeShop())("view_cart")
    assert out["items"] == [] and "no cart yet" in out["note"]


# -- Login ------------------------------------------------------------------------

async def test_access_token_is_reused_then_renewed(use):
    shop = FakeShop(cart={"100": 1})
    call = use(shop)
    await call("view_cart")
    await call("view_cart")
    assert len(shop.calls("POST", "token/refresh")) == 1

    shop.access = "revoked"  # the shop stops accepting the token it gave out
    out = await call("view_cart")
    assert out["items"][0]["code"] == "100"
    assert len(shop.calls("POST", "token/refresh")) == 2


async def test_nearly_expired_token_is_renewed_first(use):
    shop = FakeShop(cart={})
    shop.access_lifetime = 60  # less than the safety margin
    call = use(shop)
    await call("view_cart")
    await call("view_cart")
    # Two logged-in requests per view_cart (me, then the cart), each with a fresh token.
    assert len(shop.calls("POST", "token/refresh")) == 4


@pytest.mark.parametrize("token", [None, "bad"])
async def test_cart_without_a_good_token_says_what_to_do(use, token):
    with pytest.raises(ToolError, match="TOMMY_REFRESH_TOKEN"):
        await use(FakeShop(cart={}), token=token)("view_cart")


# -- Orders -----------------------------------------------------------------------

async def test_order_history(use):
    call = use(FakeShop())
    short = await call("order_history")
    assert [(o["order_number"], o["date"]) for o in short["orders"]] == [
        ("P2", "2026-09-01"), ("P1", "2026-08-01")]
    assert "items" not in short["orders"][0]

    full = await call("order_history", limit=1, include_items=True)
    assert [i["code"] for i in full["orders"][0]["items"]] == ["300"]


# -- Quantities -------------------------------------------------------------------

@pytest.mark.parametrize("wanted, step, minimum, expected", [
    (0, 0.5, 0.5, 0), (1.2, 0.5, 0.5, 1.0), (1.25, 0.5, 0.5, 1.5), (0.1, 0.5, 0.5, 0.5),
    (0.3, 0.1, 0.5, 0.5), (0.7, 0.1, 0, 0.7), (2.4, 1, 1, 2), (0.2, 1, 1, 1),
])
def test_round_amount(wanted, step, minimum, expected):
    assert round_amount(wanted, step, minimum) == expected
