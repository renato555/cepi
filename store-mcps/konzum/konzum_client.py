"""Thin async client for the Konzum web shop.

Cart and order calls use the Spree v1 REST API at /web/api/v1 with a personal
X-Spree-Token. Search and sales parse the public HTML pages, because the Spree
products API is locked down.

Quantities: Spree stores a line item's quantity as a count of *steps*. Loose
produce has a quantity_step below 1 (paprika 0.5 kg, garlic 0.25 kg), so
"quantity 1" of paprika means half a kilo. This client hides that: everything it
accepts and returns is in the product's own unit (kg or pieces).
"""

import asyncio
import math
import re
import time
from collections import deque
from typing import Any

import httpx
from selectolax.lexbor import LexborHTMLParser, LexborNode

BASE = "https://www.konzum.hr"
API = f"{BASE}/web/api/v1"
CART_URL = f"{BASE}/web/cart"
SALES_PATH = "/web/posebne-ponude"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

# Be gentle with the shop.
MAX_CONCURRENT = 3
MAX_PER_MINUTE = 90
PAGE_TTL = 10 * 60
HISTORY_TTL = 60 * 60
STEP_TTL = 24 * 60 * 60

PAGE_SIZE = 50        # what one search page holds; also the most a tool returns
PURCHASE_ORDERS = 10  # how many past orders count as "bought before"

TOKEN_HELP = ("Cart and orders won't work until the person who runs it puts a valid one in "
              "its settings (see the README). Tell them, and don't try another way.")


class KonzumError(Exception):
    """Anything that went wrong talking to konzum.hr."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class AuthError(KonzumError):
    """Token missing, invalid, or revoked."""


class Cache:
    """Small in-memory cache with a lifetime per entry."""

    def __init__(self, max_entries: int = 200):
        self._max = max_entries
        self._data: dict[Any, tuple[float, Any]] = {}

    def get(self, key):
        expires, value = self._data.get(key, (0.0, None))
        if expires > time.monotonic():
            return value
        self._data.pop(key, None)
        return None

    def set(self, key, value, ttl: float) -> None:
        self._data.pop(key, None)
        while len(self._data) >= self._max:
            self._data.pop(next(iter(self._data)))  # oldest first
        self._data[key] = (time.monotonic() + ttl, value)


class RateLimiter:
    """Makes callers wait once `limit` requests have started in the last `period` seconds."""

    def __init__(self, limit: int, period: float = 60.0):
        self._limit, self._period = limit, period
        self._starts: deque[float] = deque()
        self._lock = asyncio.Lock()

    async def wait(self) -> None:
        async with self._lock:
            while True:
                now = time.monotonic()
                while self._starts and now - self._starts[0] >= self._period:
                    self._starts.popleft()
                if len(self._starts) < self._limit:
                    self._starts.append(now)
                    return
                await asyncio.sleep(self._period - (now - self._starts[0]))


class Shared:
    """What all accounts of one server have in common: the request limits, because Konzum sees
    one address, and the public pages. Nothing that was read with a token belongs here."""

    def __init__(self):
        self.pages = Cache()
        self.slots = asyncio.Semaphore(MAX_CONCURRENT)
        self.limiter = RateLimiter(MAX_PER_MINUTE)


class KonzumClient:
    """The shop as one account sees it."""

    def __init__(self, token: str | None = None,
                 transport: httpx.AsyncBaseTransport | None = None,
                 shared: Shared | None = None):
        self._token = token
        self._api = httpx.AsyncClient(
            base_url=API, timeout=30, transport=transport,
            headers={"X-Spree-Token": token or "", "Accept": "application/json"},
        )
        self._web = httpx.AsyncClient(
            base_url=BASE, timeout=30, transport=transport, follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )
        self._cache = Cache()  # this account's own
        self._shared = shared or Shared()
        self._cart_lock = asyncio.Lock()

    @property
    def has_token(self) -> bool:
        return bool(self._token)

    # -- HTTP -------------------------------------------------------------

    async def _send(self, http: httpx.AsyncClient, method: str, path: str,
                    **kwargs) -> httpx.Response:
        async with self._shared.slots:
            await self._shared.limiter.wait()
            try:
                return await http.request(method, path, **kwargs)
            except httpx.HTTPError as exc:
                raise KonzumError(f"konzum.hr unreachable: {type(exc).__name__}") from exc

    async def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        if not self._token:
            raise AuthError(f"This server has no Konzum token for this account. {TOKEN_HELP}")
        resp = await self._send(self._api, method, path, **kwargs)
        if resp.status_code == 401:
            raise AuthError(f"Konzum rejected this account's token. {TOKEN_HELP}")
        if resp.status_code >= 400:
            raise KonzumError(f"HTTP {resp.status_code} {_error_text(resp)}".strip(),
                              resp.status_code)
        return resp

    async def _get_page(self, path: str, params: dict) -> str:
        resp = await self._send(self._web, "GET", path, params=params)
        # The bot check answers 202 with an empty challenge page, not an error status.
        if resp.status_code != 200:
            raise KonzumError(f"{path} failed: HTTP {resp.status_code}", resp.status_code)
        return resp.text

    # -- Orders -----------------------------------------------------------

    async def current_order(self) -> dict | None:
        """The open cart with its line items, or None if there isn't one."""
        try:
            resp = await self._request("GET", "/orders/current")
        except KonzumError as exc:
            if exc.status == 404:
                return None
            raise
        return resp.json() if resp.content else None

    async def get_order(self, number: str) -> dict:
        return (await self._request("GET", f"/orders/{number}")).json()

    async def past_orders(self, limit: int) -> list[dict]:
        """Completed orders, newest first, without line items."""
        # One extra, because the open cart is listed too.
        resp = await self._request("GET", "/orders/mine", params={"per_page": limit + 1})
        orders = resp.json().get("orders", [])
        return [o for o in orders
                if o.get("completed_at") and o.get("state") != "canceled"][:limit]

    async def past_order(self, number: str) -> dict:
        """A completed order with its line items. These no longer change, so cache them."""
        key = ("order", number)
        if (order := self._cache.get(key)) is None:
            order = await self.get_order(number)
            self._cache.set(key, order, STEP_TTL)
        return order

    async def purchases(self) -> dict[int, dict]:
        """variant_id -> {"times", "last"} over the most recent orders."""
        if (found := self._cache.get("purchases")) is not None:
            return found
        orders = await self.past_orders(PURCHASE_ORDERS)
        full = await asyncio.gather(*(self.past_order(o["number"]) for o in orders))
        found = {}
        for order in full:  # newest first, so the first sighting is the latest purchase
            for vid in {li["variant_id"] for li in order.get("line_items", [])}:
                seen = found.setdefault(vid, {"times": 0, "last": order["completed_at"][:10]})
                seen["times"] += 1
        self._cache.set("purchases", found, HISTORY_TTL)
        return found

    # -- Cart -------------------------------------------------------------

    async def _variant_step(self, variant_id: int) -> float:
        key = ("step", variant_id)
        if (step := self._cache.get(key)) is None:
            step = _step((await self._request("GET", f"/variants/{variant_id}")).json())
            self._cache.set(key, step, STEP_TTL)
        return step

    async def set_cart(self, wanted: dict[int, float]) -> tuple[dict | None, list[dict]]:
        """Set total quantities (variant_id -> kg or pieces; 0 removes) in the open cart.

        Every product is looked up before the first change, so an unknown one means
        nothing is changed. After that, one refused product (usually out of stock)
        does not stop the rest. Returns (updated cart, per-item results).
        """
        async with self._cart_lock:
            order = await self.current_order()
            lines = {li["variant_id"]: li for li in (order or {}).get("line_items", [])}
            steps = await self._steps_for(wanted, lines)

            if order is None and any(count for count, _ in steps.values()):
                order = (await self._request("POST", "/orders", json={})).json()
            if order is None:
                return None, [{"variant_id": vid, "quantity": 0, "status": "not_in_cart"}
                              for vid in wanted]

            number = order["number"]
            results = []
            for vid, (count, step) in steps.items():
                res: dict[str, Any] = {"variant_id": vid, "quantity": _amount(count, step)}
                try:
                    res["status"] = await self._set_line(number, vid, lines.get(vid), count)
                except AuthError:
                    raise
                except KonzumError as exc:
                    res.update(status="error", detail=str(exc))
                results.append(res)

            try:
                order = await self.get_order(number)
            except KonzumError as exc:
                raise KonzumError("The cart was probably changed, but reading it back failed "
                                  f"({exc}). Check with view_cart.") from exc

        after = {li["variant_id"]: li for li in order.get("line_items", [])}
        for res in results:
            count, step = steps[res["variant_id"]]
            now = (after.get(res["variant_id"]) or {}).get("quantity") or 0
            if res["status"] != "error" and now != count:
                res.update(status="error", detail="the change did not stick; possibly out of "
                                                  "stock for your delivery location")
            if res["status"] == "error":
                res["quantity"] = _amount(now, step)
        return order, results

    async def _steps_for(self, wanted: dict[int, float],
                         lines: dict[int, dict]) -> dict[int, tuple[int, float]]:
        """variant_id -> (step count, step size). Raises if any product is unknown."""
        async def look_up(vid: int) -> float | KonzumError:
            if vid in lines:
                return _step(lines[vid].get("variant") or {})
            if wanted[vid] == 0:
                return 1.0  # not in the cart and not wanted: nothing to look up
            try:
                return await self._variant_step(vid)
            except AuthError:
                raise
            except KonzumError as exc:
                return exc

        found = dict(zip(wanted, await asyncio.gather(*(look_up(v) for v in wanted))))
        bad = [f"{vid} ({step})" for vid, step in found.items() if isinstance(step, KonzumError)]
        if bad:
            raise KonzumError("Nothing was changed. Could not look up variant_id "
                              + ", ".join(bad))
        return {vid: (_step_count(wanted[vid], step), step) for vid, step in found.items()}

    async def _set_line(self, number: str, vid: int, line: dict | None, count: int) -> str:
        items = f"/orders/{number}/line_items"
        if count == 0:
            if not line:
                return "not_in_cart"
            await self._request("DELETE", f"{items}/{line['id']}")
            return "removed"
        if not line:
            await self._request("POST", items,
                                json={"line_item": {"variant_id": vid, "quantity": count}})
            return "added"
        if line.get("quantity") == count:
            return "unchanged"
        await self._request("PUT", f"{items}/{line['id']}",
                            json={"line_item": {"quantity": count}})
        return "updated"

    # -- Search and sales (HTML) --------------------------------------------

    async def _listing(self, path: str, params: dict) -> dict:
        """One parsed listing page: {"items", "more", "categories"}."""
        key = (path, tuple(sorted(params.items())))
        if (page := self._shared.pages.get(key)) is None:
            page = parse_listing(await self._get_page(path, params))
            self._shared.pages.set(key, page, PAGE_TTL)
        return page

    async def search(self, term: str) -> dict:
        return await self._listing("/web/search", {
            "search[scope]": "products", "search[term]": term,
            "per_page": PAGE_SIZE, "page": 1,
        })

    async def sale_categories(self) -> dict[str, str]:
        """Category name -> filter id, as offered on the sales page."""
        if (cats := self._shared.pages.get("sale_categories")) is None:
            cats = (await self._listing(SALES_PATH, {"per_page": 1, "page": 1}))["categories"]
            self._shared.pages.set("sale_categories", cats, STEP_TTL)
        return cats

    async def sales(self, page: int, per_page: int, category_id: str | None = None,
                    multiplus: bool = False) -> dict:
        params: dict[str, Any] = {"per_page": per_page, "page": page}
        if multiplus:
            params["multiplus_bonus"] = "true"
        if category_id:
            params["filters[Kategorije][]"] = category_id
        listing = await self._listing(SALES_PATH, params)
        if listing["categories"] and not category_id and not multiplus:
            self._shared.pages.set("sale_categories", listing["categories"], STEP_TTL)
        return listing


# -- Helpers ----------------------------------------------------------------

def _error_text(resp: httpx.Response) -> str:
    """Spree 422s carry {"errors": {field: [messages]}}; surface just the messages."""
    try:
        body = resp.json()
        errors = body.get("errors")
        if isinstance(errors, dict):
            msgs = [m for field, ms in errors.items() if field != "base" for m in ms]
            return "; ".join(msgs or errors.get("base", []))
        return str(body.get("error") or errors or "")[:200]
    except (ValueError, AttributeError):
        return ""  # an HTML error page helps nobody


def _step(variant: dict) -> float:
    try:
        step = float(variant.get("quantity_step") or 1)
    except (TypeError, ValueError):
        step = 1.0
    return step if step > 0 else 1.0


def _step_count(wanted: float, step: float) -> int:
    """Nearest whole number of steps, halves up; anything above 0 buys at least one."""
    if wanted <= 0:
        return 0
    return max(1, math.floor(round(wanted / step, 6) + 0.5))


def _amount(steps: float, step: float) -> float:
    """Steps -> quantity in the product's unit, without float noise (3 × 0.1)."""
    return round(steps * step, 3)


_UNIT_PRICE_RE = re.compile(r"Cijena za j\.m\.:\s*([\d.,]+\s*€/\w+)")
_LOWEST_30D_RE = re.compile(r"NC 30 dana:\s*([\d.,]+\s*€/\w+)")
_VALID_RE = re.compile(r"Vrijedi do:\s*(\d[\d.]*\d)")
_MULTIPLUS_RE = re.compile(r"Uz MultiPlusCard\s*(-\s*\d+\s*%)")


def _parse_card(card: LexborNode) -> dict | None:
    """One product card. Optional fields are left out when the card doesn't have them."""
    button = card.css_first("button.btn-add-to-cart")
    impression = card.css_first('div[data-ga-type="productImpression"]')
    if not (button and impression and button.attributes.get("data-id")):
        return None

    info = impression.attributes
    qty_input = card.css_first("input.js-input")
    unit = (qty_input.attributes.get("data-unit") if qty_input else None) or "kom"
    price = info.get("data-ga-price") or ""
    text = card.text(separator=" ", strip=True)

    def grab(pattern: re.Pattern) -> str | None:
        match = pattern.search(text)
        return match.group(1) if match else None

    unit_price = grab(_UNIT_PRICE_RE)
    if unit_price == f"{price}/{unit}":
        unit_price = None
    step = _step({"quantity_step": info.get("data-ga-quantitystep")})
    badges = [b.text(strip=True) for b in card.css(".badge-wrapper .badge")]
    unavailable = (card.css_matches("article.out-of-stock")
                   or "disabled" in button.attributes)

    item = {
        # The button's data-id is the variant_id the cart needs; it sometimes
        # differs from the product id elsewhere on the card.
        "variant_id": int(button.attributes["data-id"]),
        "name": (info.get("data-ga-name") or "").strip(),
        "price": price,
        "unit": unit,
        "unit_price": unit_price,
        "quantity_step": step if step != 1 else None,
        "deal": ", ".join(b for b in badges if b and b != "!") or None,
        "multiplus_discount": grab(_MULTIPLUS_RE),
        "lowest_price_30d": grab(_LOWEST_30D_RE),
        "valid_until": grab(_VALID_RE),
        "unavailable": unavailable or None,
    }
    return {k: v for k, v in item.items() if v is not None}


def parse_listing(html: str) -> dict:
    page = LexborHTMLParser(html)
    items: dict[int, dict] = {}
    for card in page.css("article.product-item"):
        if item := _parse_card(card):
            items.setdefault(item["variant_id"], item)
    categories = {}
    for box in page.css('input[name="filters[Kategorije][]"]'):
        if (value := box.attributes.get("value")) and box.parent:
            categories[" ".join(box.parent.text(separator=" ").split())] = value
    return {
        "items": list(items.values()),
        "more": page.css_first('ul.pagination a[rel="next"]') is not None,
        "categories": categories,
    }


def summarize_order(order: dict | None) -> dict:
    """Compact order for tool output, with quantities in kg or pieces."""
    order = order or {}
    items = []
    for li in order.get("line_items", []):
        variant = li.get("variant") or {}
        items.append({
            "variant_id": li.get("variant_id"),
            "name": variant.get("name") or li.get("name"),
            "quantity": _amount(li.get("quantity") or 0, _step(variant)),
            "price": li.get("display_price") or li.get("price"),
            "total": li.get("display_total") or li.get("total"),
        })
    return {"total": order.get("display_total") or order.get("total") or "0,00 €",
            "items": items}
