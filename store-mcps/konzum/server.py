"""MCP server for the Konzum web shop: search, sales, cart and past orders.

Checkout and payment are deliberately left out: you place the order yourself in
the Konzum app or website.
"""

import asyncio
import hmac
import logging
import os
import sys
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Annotated

import uvicorn
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from konzum_client import CART_URL, KonzumClient, KonzumError, Shared, summarize_order

logging.getLogger("httpx").setLevel(logging.WARNING)

mcp = FastMCP("konzum", instructions=(
    "Konzum is a Croatian supermarket. Product names and search terms are Croatian. "
    "To fill a cart: search_items for everything in one call, then update_cart once. "
    "Prefer products marked bought_before. The user places the order themselves at "
    f"{CART_URL}."
))

READ = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=True,
                        openWorldHint=True)

Term = Annotated[str, Field(min_length=2, max_length=80)]


class CartItem(BaseModel):
    variant_id: int = Field(gt=0, description="From search_items, browse_sales, view_cart "
                                              "or order_history.")
    quantity: float = Field(ge=0, le=500, allow_inf_nan=False, description=(
        "Total wanted in the cart, not an amount to add: kilograms for 'kg' products "
        "(e.g. 1.5), pieces for 'kom' products. 0 removes the product."))


CLIENT = "konzum.client"  # where RequireKey leaves the client of the account in a request


@cache
def own_client() -> KonzumClient:
    """The one account of a server that runs over stdio."""
    return KonzumClient(os.environ.get("KONZUM_TOKEN", "").strip() or None)


def client() -> KonzumClient:
    """The account that this call is for."""
    request = mcp.get_context().request_context.request
    # Over HTTP there is always one, or this fails: never fall back to somebody's account.
    return own_client() if request is None else request.scope[CLIENT]


async def _purchases() -> tuple[dict[int, dict], str | None]:
    """Past purchases, plus a note when they can't be read. Never fails a search."""
    if not client().has_token:
        return {}, None
    try:
        return await client().purchases(), None
    except KonzumError as exc:
        return {}, f"Past purchases not marked: {exc}"


def _mark(items: list[dict], bought: dict[int, dict]) -> list[dict]:
    return [item | {"bought_before": bought[item["variant_id"]]}
            if item["variant_id"] in bought else item for item in items]


@mcp.tool(annotations=READ)
async def search_items(
    terms: Annotated[list[Term], Field(min_length=1, max_length=20)],
    limit: Annotated[int, Field(ge=1, le=50)] = 10,
) -> dict:
    """Search Konzum for one or more products. Put a whole shopping list in one call.

    Terms must be Croatian ('luk', not 'onion') and work best short. Each term returns
    up to `limit` products; those the user bought before come first, latest
    purchase on top, marked with bought_before (times, last date). `more` means there were further matches: use a
    narrower term or a higher limit.

    price is per unit ('kg' or 'kom' = piece); unit_price is per kg or litre, for
    comparing pack sizes. quantity_step is the smallest amount sold, when not 1.
    Stock depends on the delivery location and only shows up in update_cart.
    """
    async def one(term: str) -> dict:
        try:
            page = await client().search(term)
        except KonzumError as exc:
            return {"term": term, "error": str(exc)}
        # Most recently bought first; the rest keep the shop's order.
        items = sorted(_mark(page["items"], bought), reverse=True,
                       key=lambda i: i.get("bought_before", {}).get("last", ""))
        return {"term": term, "items": items[:limit],
                "more": page["more"] or len(items) > limit}

    bought, note = await _purchases()
    results = await asyncio.gather(*(one(term) for term in terms))
    return {"results": results} | ({"note": note} if note else {})


@mcp.tool(annotations=READ)
async def browse_sales(
    category: str = "",
    page: Annotated[int, Field(ge=1)] = 1,
    limit: Annotated[int, Field(ge=1, le=50)] = 20,
    multiplus_only: bool = False,
) -> dict:
    """Browse what is on sale at Konzum, e.g. for "what's worth stocking up on?".

    The full list is thousands of items, so pass a category when you can, such as
    'Meso i riba', 'Voće i povrće' or 'Mliječni proizvodi i jaja'. The first page
    without a category also lists all category names. multiplus_only shows deals for
    MultiPlus card holders.

    Products look the same as in search_items, plus deal, lowest_price_30d (compare it
    with price to judge the discount), multiplus_discount and valid_until.
    """
    result: dict = {"page": page}
    category_id = None
    if category.strip():
        cats = await client().sale_categories()
        by_name = {name.casefold(): cid for name, cid in cats.items()}
        category_id = by_name.get(category.strip().casefold())
        if category_id is None:
            return {"error": f"No category named {category!r}.", "categories": sorted(cats)}

    bought, note = await _purchases()
    listing = await client().sales(page, limit, category_id, multiplus_only)
    result.update(items=_mark(listing["items"], bought), more=listing["more"])
    if page == 1 and not category_id:
        result["categories"] = sorted(listing["categories"])
    if note:
        result["note"] = note
    return result


@mcp.tool(annotations=READ)
async def view_cart() -> dict:
    """Show the Konzum cart: products, quantities (kg or pieces), prices and total.

    checkout_url is where the user reviews the cart and pays.
    """
    return summarize_order(await client().current_order()) | {"checkout_url": CART_URL}


@mcp.tool(annotations=WRITE)
async def update_cart(
    items: Annotated[list[CartItem], Field(min_length=1, max_length=100)],
) -> dict:
    """Set quantities in the Konzum cart, for any number of products in one call.

    Products not listed stay as they are. Amounts are rounded to what Konzum sells
    (loose paprika comes in 0.5 kg steps). If the list is invalid or contains an
    unknown product, nothing is changed.

    Returns a result per product (added, updated, unchanged, removed, not_in_cart or
    error) with the quantity now in the cart, and the whole cart. "nije dostupna" means
    out of stock for the user's delivery location: offer an alternative instead of
    retrying. Give the user checkout_url so they can review and pay.
    """
    wanted = {item.variant_id: item.quantity for item in items}
    if len(wanted) != len(items):
        raise ValueError("Nothing was changed: a variant_id is listed more than once.")
    order, results = await client().set_cart(wanted)
    return {"results": results,
            "cart": summarize_order(order) | {"checkout_url": CART_URL}}


@mcp.tool(annotations=READ)
async def order_history(
    limit: Annotated[int, Field(ge=1, le=20)] = 5,
    include_items: bool = False,
) -> dict:
    """List completed Konzum orders, newest first: number, date and total.

    include_items adds every product with its variant_id and quantity, ready for
    update_cart when the user wants to repeat an order. To find one usual product,
    search_items is enough: it marks what was bought before.
    """
    orders = await client().past_orders(limit)
    if include_items:
        orders = await asyncio.gather(*(client().past_order(o["number"]) for o in orders))
    result = []
    for order in orders:
        summary = summarize_order(order)
        if not include_items:
            del summary["items"]
        result.append({"order_number": order.get("number"),
                       "date": (order.get("completed_at") or "")[:10]} | summary)
    return {"orders": result}


# -- Running on a server ------------------------------------------------------

MIN_KEY_LENGTH = 32


def read_accounts(env: Mapping[str, str]) -> dict[str, str | None]:
    """key -> Konzum token, from KONZUM_MCP_KEY and KONZUM_TOKEN, and from every pair of them
    with the same ending (KONZUM_MCP_KEY_2 and KONZUM_TOKEN_2)."""
    def endings(name: str) -> dict[str, str]:
        return {var.removeprefix(name): value.strip() for var, value in env.items()
                if (var == name or var.startswith(f"{name}_")) and value.strip()}

    keys, tokens = endings("KONZUM_MCP_KEY"), endings("KONZUM_TOKEN")
    if not keys:
        raise SystemExit("Set KONZUM_MCP_KEY. The HTTP server doesn't start without a key.")
    if without_key := sorted(tokens.keys() - keys.keys()):
        raise SystemExit(f"KONZUM_TOKEN{without_key[0]} has no KONZUM_MCP_KEY{without_key[0]}.")
    accounts: dict[str, str | None] = {}
    for ending, key in sorted(keys.items()):
        if len(key) < MIN_KEY_LENGTH:
            raise SystemExit(f"KONZUM_MCP_KEY{ending} has to be a random secret of at least "
                             f"{MIN_KEY_LENGTH} characters.")
        if key in accounts:
            raise SystemExit(f"KONZUM_MCP_KEY{ending} is the same as another account's key.")
        accounts[key] = tokens.get(ending)
    return accounts


class RequireKey:
    """Refuses every HTTP request without `Authorization: Bearer <key>`, and says whose it is."""

    def __init__(self, app, clients: Mapping[str, KonzumClient]):
        self._app = app
        self._clients = [(f"Bearer {key}".encode(), client) for key, client in clients.items()]

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            sent = dict(scope["headers"]).get(b"authorization", b"")
            # Compares with every key, so timing doesn't tell which one was close.
            found = [client for expected, client in self._clients
                     if hmac.compare_digest(sent, expected)]
            if not found:
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"text/plain"),
                                        (b"www-authenticate", b"Bearer")]})
                await send({"type": "http.response.body", "body": b"Unauthorized"})
                return
            scope = {**scope, CLIENT: found[0]}
        elif scope["type"] != "lifespan":
            return
        await self._app(scope, receive, send)


def http_app(clients: Mapping[str, KonzumClient]):
    """The MCP at /mcp, for whoever has a key. Stateless, so a restart loses nothing."""
    mcp.settings.stateless_http = True
    mcp.settings.json_response = True
    # The Host check protects keyless local servers; here it would only reject the public name.
    mcp.settings.transport_security = TransportSecuritySettings(
        enable_dns_rebinding_protection=False)
    return RequireKey(mcp.streamable_http_app(), clients)


def main() -> None:
    load_dotenv(Path(__file__).parent / ".env")
    if "--http" not in sys.argv[1:]:
        mcp.run()
        return
    shared = Shared()
    clients = {key: KonzumClient(token, shared=shared)
               for key, token in read_accounts(os.environ).items()}
    uvicorn.run(http_app(clients), host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", "8080")), log_level="info", access_log=False)


if __name__ == "__main__":
    main()
