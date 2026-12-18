"""MCP server for the Tommy web shop: search, sales, cart and past orders.

Checkout and payment are deliberately left out: you place the order yourself on
tommy.hr or in the Tommy app.
"""

import asyncio
import hmac
import logging
import os
import sys
from functools import cache
from pathlib import Path
from typing import Annotated

import uvicorn
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from tommy_client import (CHECKOUT_URL, STORE_HELP, TommyClient, TommyError, order_store,
                          summarize_order, summarize_product)

logging.getLogger("httpx").setLevel(logging.WARNING)

mcp = FastMCP("tommy", instructions=(
    "Tommy is a Croatian supermarket chain. Product names and search terms are Croatian. "
    "Prices and stock depend on the store. To fill a cart: search_items for everything in one "
    "call, then update_cart once. Prefer products marked bought_before. The user places the "
    f"order themselves at {CHECKOUT_URL}."
))

READ = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True,
                        openWorldHint=True)

Term = Annotated[str, Field(min_length=2, max_length=80)]


class CartItem(BaseModel):
    code: str = Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_-]+$", description=(
        "From search_items, browse_sales, view_cart or order_history."))
    quantity: float = Field(ge=0, le=500, allow_inf_nan=False, description=(
        "Total wanted in the cart, not an amount to add: kilograms for 'kg' products "
        "(e.g. 1.5), pieces for 'kom' products. 0 removes the product."))


@cache
def client() -> TommyClient:
    """One client for the whole process, so its cache, login and request limit are shared."""
    return TommyClient(os.environ.get("TOMMY_REFRESH_TOKEN", "").strip() or None,
                       os.environ.get("TOMMY_STORE", "").strip() or None)


async def _store() -> tuple[str | None, dict]:
    """The store prices are for: the open cart's, else TOMMY_STORE. Plus what to tell the user."""
    info: dict = {}
    order = None
    if client().has_token:
        try:
            order = await client().current_order()
        except TommyError as exc:
            info["note"] = f"Couldn't read the cart, so prices are for the default store: {exc}"
    code = order_store(order) or client().default_store
    if not code:
        info["note"] = f"No store chosen, so prices and stock may differ from your store. {STORE_HELP}"
        return None, info
    try:
        info["store"] = (await client().store(code)).get("name") or code
    except TommyError as exc:
        info["note"] = str(exc)
        info["store"] = code
    return code, info


async def _purchases() -> tuple[dict[str, dict], str | None]:
    """Past purchases, plus a note when they can't be read. Never fails a search."""
    if not client().has_token:
        return {}, None
    try:
        return await client().purchases(), None
    except TommyError as exc:
        return {}, f"Past purchases not marked: {exc}"


def _items(products: list[dict], bought: dict[str, dict]) -> list[dict]:
    items = [summarize_product(p) for p in products]
    return [item | {"bought_before": bought[item["code"]]} if item["code"] in bought else item
            for item in items]


def _with_notes(result: dict, info: dict, *notes: str | None) -> dict:
    notes = [n for n in (info.get("note"), *notes) if n]
    result = ({"store": info["store"]} if "store" in info else {}) | result
    return result | ({"note": " ".join(notes)} if notes else {})


@mcp.tool(annotations=READ)
async def search_items(
    terms: Annotated[list[Term], Field(min_length=1, max_length=20)],
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
) -> dict:
    """Search Tommy for one or more products. Put a whole shopping list in one call.

    Terms must be Croatian ('luk', not 'onion') and work best short. Each term returns
    up to `limit` products; those the user bought before come first, latest purchase
    on top, marked with bought_before (times, last date). `more` means there were
    further matches: use a narrower term or a higher limit.

    price is per unit ('kg' or 'kom' = piece); unit_price is per kg or litre, for
    comparing pack sizes. quantity_step is the smallest amount sold by weight.
    Prices and stock are for the store named in the result; unavailable means not
    sold there right now. Deals show deal, old_price, lowest_price_30d and valid_until.
    """
    async def one(term: str) -> dict:
        try:
            page = await client().search(term, store)
        except TommyError as exc:
            return {"term": term, "error": str(exc)}
        # Most recently bought first; the rest keep the shop's order.
        items = sorted(_items(page["products"], bought), reverse=True,
                       key=lambda i: i.get("bought_before", {}).get("last", ""))
        return {"term": term, "items": items[:limit],
                "more": page["more"] or len(items) > limit}

    (store, info), (bought, note) = await asyncio.gather(_store(), _purchases())
    results = await asyncio.gather(*(one(term) for term in terms))
    return _with_notes({"results": results}, info, note)


@mcp.tool(annotations=READ)
async def browse_sales(
    category: str = "",
    page: Annotated[int, Field(ge=1)] = 1,
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
) -> dict:
    """Browse what is on sale at Tommy in one category: available first, biggest discount first.

    Pass a category name such as 'Meso', 'Voće i povrće' or 'Mliječni proizvodi i
    jaja'; subcategories such as 'Piletina i puretina' work too. Without one, or with an
    unknown one, this returns the category names.

    Products look the same as in search_items: deal is the discount, old_price the
    price before it, lowest_price_30d the lowest price of the last 30 days and
    valid_until its last day.
    """
    cats = await client().categories()
    found = cats.get(category.strip().casefold()) if category.strip() else None
    if found is None:
        top = sorted(c["name"] for c in cats.values() if c["top"])
        result = {"categories": top}
        if category.strip():
            result["error"] = f"No category named {category!r}. Subcategories work too."
        return result

    (store, info), (bought, note) = await asyncio.gather(_store(), _purchases())
    products = await client().category_products(found["code"], store)
    on_sale = sorted((p for p in products if (p.get("variants") or [{}])[0]
                      .get("discountPercentage")),
                     key=lambda p: ((p.get("currentChannel") or {}).get("productAvailable") is False,
                                    -(p["variants"][0]["discountPercentage"] or 0)))
    start = (page - 1) * limit
    result = {"category": found["name"], "page": page,
              "items": _items(on_sale[start:start + limit], bought),
              "more": len(on_sale) > start + limit}
    return _with_notes(result, info, note)


@mcp.tool(annotations=READ)
async def view_cart() -> dict:
    """Show the Tommy cart: store, products, quantities (kg or pieces), prices and total.

    checkout_url is where the user reviews the cart and pays.
    """
    order = await client().current_order()
    if order is None:
        return {"items": [], "note": f"There is no cart yet. update_cart starts one at the "
                                     f"default store if TOMMY_STORE is set; otherwise: {STORE_HELP}"}
    return summarize_order(order) | {"checkout_url": CHECKOUT_URL}


@mcp.tool(annotations=WRITE)
async def update_cart(
    items: Annotated[list[CartItem], Field(min_length=1, max_length=100)],
) -> dict:
    """Set quantities in the Tommy cart, for any number of products in one call.

    Products not listed stay as they are. Amounts are rounded to what Tommy sells
    (bananas come in 0.5 kg steps). If the list is invalid or contains an unknown
    product, nothing is changed. With no cart yet, this starts a pickup cart at the
    default store.

    Returns a result per product (added, updated, unchanged, removed, not_in_cart or
    error) with the quantity now in the cart, and the whole cart. For an unavailable
    product, offer an alternative instead of retrying. Give the user checkout_url so
    they can review and pay.
    """
    wanted = {item.code: item.quantity for item in items}
    if len(wanted) != len(items):
        raise ValueError("Nothing was changed: a code is listed more than once.")
    order, results = await client().set_cart(wanted)
    return {"results": results,
            "cart": summarize_order(order) | {"checkout_url": CHECKOUT_URL}}


@mcp.tool(annotations=READ)
async def order_history(
    limit: Annotated[int, Field(ge=1, le=20)] = 5,
    include_items: bool = False,
) -> dict:
    """List placed Tommy orders, newest first: number, date and total.

    include_items adds every product with its code and quantity, ready for
    update_cart when the user wants to repeat an order. To find one usual product,
    search_items is enough: it marks what was bought before.
    """
    orders = await client().past_orders(limit)
    if include_items:
        orders = await asyncio.gather(*(client().past_order(o) for o in orders))
    result = []
    for order in orders:
        summary = summarize_order(order)
        if not include_items:
            summary.pop("items", None)
        result.append({"order_number": order.get("number"),
                       "date": (order.get("checkoutCompletedAt") or "")[:10]} | summary)
    return {"orders": result}


# -- Finding your store -------------------------------------------------------

async def print_stores(city: str) -> None:
    stores = await client().stores()
    wanted = city.casefold()
    for s in sorted(stores, key=lambda s: ((s.get("address") or {}).get("city") or "",
                                           s.get("name") or "")):
        address = s.get("address") or {}
        if wanted not in f"{s.get('name')} {address.get('city')}".casefold():
            continue
        pickup = any(f.get("code") == "order-pickup" for f in s.get("features") or [])
        print(f"{s.get('code'):45} {s.get('name')}, {address.get('street')}, "
              f"{address.get('city')}{'' if pickup else '  (no pickup)'}")


# -- Running on a server ------------------------------------------------------

MIN_KEY_LENGTH = 32


class RequireKey:
    """Refuses every HTTP request without `Authorization: Bearer <key>`."""

    def __init__(self, app, key: str):
        self._app = app
        self._expected = f"Bearer {key}".encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            sent = dict(scope["headers"]).get(b"authorization", b"")
            if not hmac.compare_digest(sent, self._expected):
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"text/plain"),
                                        (b"www-authenticate", b"Bearer")]})
                await send({"type": "http.response.body", "body": b"Unauthorized"})
                return
        elif scope["type"] != "lifespan":
            return
        await self._app(scope, receive, send)


def http_app(key: str):
    """The MCP at /mcp, behind the key. Stateless, so a restart loses nothing."""
    if len(key) < MIN_KEY_LENGTH:
        raise SystemExit(f"Set TOMMY_MCP_KEY to a random secret of at least {MIN_KEY_LENGTH} "
                         "characters. The HTTP server doesn't start without one.")
    mcp.settings.stateless_http = True
    mcp.settings.json_response = True
    # The Host check protects keyless local servers; here it would only reject the public name.
    mcp.settings.transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=False)
    return RequireKey(mcp.streamable_http_app(), key)


def main() -> None:
    load_dotenv(Path(__file__).parent / ".env")
    args = sys.argv[1:]
    if args[:1] == ["--stores"]:
        asyncio.run(print_stores(" ".join(args[1:])))
        return
    if "--http" not in args:
        mcp.run()
        return
    uvicorn.run(http_app(os.environ.get("TOMMY_MCP_KEY", "").strip()),
                host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", "8080")), log_level="info")


if __name__ == "__main__":
    main()
