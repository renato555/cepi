"""Thin async client for the Tommy web shop.

www.tommy.hr is a front end for the API at spiza.tommy.hr. Search, stores and
categories are public. The cart and past orders need a login: a personal refresh
token is exchanged for an access token that lasts an hour, and exchanged again
when that runs out.

Prices come in cents and depend on the store. Products are sold by the piece
('kom') or by weight ('kg'); for weighed products the cart holds the weight in
kg. Everything this client takes and returns is in the product's own unit.
"""

import asyncio
import base64
import json
import math
import time
from collections import deque
from typing import Any

import httpx

API = "https://spiza.tommy.hr/api/v2/shop"
REFRESH_URL = "https://spiza.tommy.hr/shop-api/token/refresh"
CHECKOUT_URL = "https://www.tommy.hr/placanje/prvi-korak"
HEADERS = {"X-Tommy-Client": "TommyWeb/1.0.0", "Accept": "application/ld+json"}
PICKUP = "preuzimanje-u-poslovnici"

# Be gentle with the shop.
MAX_CONCURRENT = 3
MAX_PER_MINUTE = 90
PAGE_TTL = 10 * 60
HISTORY_TTL = 60 * 60
DAY = 24 * 60 * 60
TOKEN_MARGIN = 2 * 60  # renew the access token this long before it runs out

SEARCH_SIZE = 50       # products per search; also the most a tool returns
CATEGORY_PAGE = 200
CATEGORY_PAGES = 10    # at most 2,000 products read per category
PURCHASE_ORDERS = 10   # how many past orders count as "bought before"

TOKEN_HELP = ("Cart and orders won't work until the person who runs it puts a valid one in "
              "TOMMY_REFRESH_TOKEN (see the README). Tell them, and don't try another way.")
STORE_HELP = ("Choose a store or a delivery address at https://www.tommy.hr, or set TOMMY_STORE "
              "(see the README).")


class TommyError(Exception):
    """Anything that went wrong talking to Tommy."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class AuthError(TommyError):
    """Refresh token missing, invalid, or expired."""


class Cache:
    """Small in-memory cache with a lifetime per entry."""

    def __init__(self, max_entries: int = 500):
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


class TommyClient:
    def __init__(self, refresh_token: str | None = None, store: str | None = None,
                 transport: httpx.AsyncBaseTransport | None = None):
        self._refresh = refresh_token
        self.default_store = store
        self._http = httpx.AsyncClient(timeout=30, transport=transport, headers=HEADERS)
        self._access: tuple[str, float] | None = None  # (token, unix time it expires)
        self._auth_lock = asyncio.Lock()
        self._cache = Cache()
        self._slots = asyncio.Semaphore(MAX_CONCURRENT)
        self._limiter = RateLimiter(MAX_PER_MINUTE)
        self._cart_lock = asyncio.Lock()

    @property
    def has_token(self) -> bool:
        return bool(self._refresh)

    # -- HTTP -------------------------------------------------------------

    async def _send(self, method: str, url: str, **kwargs) -> httpx.Response:
        async with self._slots:
            await self._limiter.wait()
            try:
                return await self._http.request(method, url, **kwargs)
            except httpx.HTTPError as exc:
                raise TommyError(f"tommy.hr unreachable: {type(exc).__name__}") from exc

    async def _access_token(self, stale: str | None = None) -> str:
        """A valid access token. `stale` is one the shop just refused: get a new one."""
        if not self._refresh:
            raise AuthError(f"This server has no Tommy token. {TOKEN_HELP}")
        async with self._auth_lock:
            if self._access:
                token, expires = self._access
                if token != stale and expires - TOKEN_MARGIN > time.time():
                    return token
            resp = await self._send("POST", REFRESH_URL, json={"refresh_token": self._refresh},
                                    headers={"Accept": "application/json"})
            if resp.status_code in (400, 401, 403, 404):
                self._access = None
                raise AuthError(f"Tommy rejected this server's refresh token. {TOKEN_HELP}")
            if resp.status_code >= 400:
                raise TommyError(f"Logging in failed: HTTP {resp.status_code}", resp.status_code)
            body = resp.json()
            token = body.get("token") or ""
            if not token:
                raise TommyError("Logging in failed: Tommy sent no token.")
            # Tommy has kept the same refresh token so far; follow it if that changes.
            self._refresh = body.get("refresh_token") or self._refresh
            self._access = (token, _expiry(token))
            return token

    async def _call(self, method: str, path: str, *, auth: bool = False,
                    params: dict | None = None, body: dict | None = None) -> httpx.Response:
        headers: dict[str, str] = {}
        content = None
        if body is not None:
            content = json.dumps(body)
            headers["Content-Type"] = ("application/merge-patch+json" if method == "PATCH"
                                       else "application/ld+json")
        token = None
        for _ in range(2):
            if auth:
                token = await self._access_token(stale=token)
                headers["Authorization"] = f"Bearer {token}"
            resp = await self._send(method, f"{API}/{path}", params=params, content=content,
                                    headers=headers)
            if not (auth and resp.status_code == 401):
                break
        if auth and resp.status_code == 401:
            raise AuthError(f"Tommy rejected this server's login. {TOKEN_HELP}")
        if resp.status_code >= 400:
            raise TommyError(f"HTTP {resp.status_code} {_error_text(resp)}".strip(),
                             resp.status_code)
        return resp

    async def _get(self, path: str, *, auth: bool = False, **params) -> Any:
        return (await self._call("GET", path, auth=auth, params=params or None)).json()

    # -- Stores and products ----------------------------------------------

    async def store(self, code: str) -> dict:
        key = ("store", code)
        if (found := self._cache.get(key)) is None:
            try:
                found = await self._get(f"channels/{code}")
            except TommyError as exc:
                if exc.status == 404:
                    raise TommyError(f"There is no Tommy store {code!r}. Check TOMMY_STORE "
                                     "(see the README).", 404) from exc
                raise
            self._cache.set(key, found, DAY)
        return found

    async def stores(self) -> list[dict]:
        """Every Tommy store."""
        if (found := self._cache.get("stores")) is None:
            found, page = [], 1
            while True:
                data = await self._get("channels", itemsPerPage=100, page=page)
                found += data.get("hydra:member", [])
                if "hydra:next" not in (data.get("hydra:view") or {}) or page >= 10:
                    break
                page += 1
            self._cache.set("stores", found, DAY)
        return found

    def _remember(self, products: list[dict], store: str | None) -> None:
        """Product details for update_cart, so it doesn't have to look them up again."""
        for product in products:
            variant = _variant(product)
            if variant.get("code"):
                self._cache.set(("product", variant["code"], store), product, PAGE_TTL)

    async def product(self, code: str, store: str | None) -> dict:
        key = ("product", code, store)
        if (found := self._cache.get(key)) is None:
            params = {"channelCode": store} if store else {}
            try:
                found = await self._get(f"products/{code}", **params)
            except TommyError as exc:
                if exc.status == 404:
                    raise TommyError("no such product", 404) from exc
                raise
            self._cache.set(key, found, PAGE_TTL)
        return found

    async def search(self, term: str, store: str | None) -> dict:
        key = ("search", term.casefold(), store)
        if (found := self._cache.get(key)) is None:
            params: dict[str, Any] = {"q": term, "itemsPerPage": SEARCH_SIZE, "page": 1}
            if store:
                params["channelCode"] = store
            data = await self._get("search", **params)
            products = data.get("hydra:member", [])
            found = {"products": products,
                     "more": (data.get("hydra:totalItems") or 0) > len(products)}
            self._cache.set(key, found, PAGE_TTL)
        self._remember(found["products"], store)
        return found

    async def categories(self) -> dict[str, dict]:
        """Category name (casefolded) -> {"code", "name", "top"} for every level."""
        if (found := self._cache.get("categories")) is None:
            found = {}

            def walk(nodes: list[dict], top: bool) -> None:
                for node in nodes:
                    if node.get("code") and node.get("name") and node.get("enabled", True):
                        found.setdefault(node["name"].casefold(),
                                         {"code": node["code"], "name": node["name"], "top": top})
                    walk(node.get("children") or [], False)

            data = await self._get("taxons")
            walk(data.get("hydra:member", []) if isinstance(data, dict) else data, True)
            self._cache.set("categories", found, DAY)
        return found

    async def category_products(self, code: str, store: str | None) -> list[dict]:
        """Every product in a category and its subcategories."""
        key = ("category", code, store)
        if (found := self._cache.get(key)) is None:
            found, page = [], 1
            while True:
                params: dict[str, Any] = {"taxonCode": code, "itemsPerPage": CATEGORY_PAGE,
                                          "page": page}
                if store:
                    params["channelCode"] = store
                data = await self._get("products", **params)
                members = data.get("hydra:member", [])
                found += members
                if (len(members) < CATEGORY_PAGE or page >= CATEGORY_PAGES
                        or len(found) >= (data.get("hydra:totalItems") or 0)):
                    break
                page += 1
            self._cache.set(key, found, PAGE_TTL)
        self._remember(found, store)
        return found

    # -- Cart and orders --------------------------------------------------

    async def current_order(self) -> dict | None:
        """The open cart with its items, or None if there isn't one."""
        cart = (await self._get("me", auth=True)).get("cartToken")
        if not cart:
            return None
        try:
            return await self._get(f"orders/{cart}", auth=True)
        except TommyError as exc:
            if exc.status == 404:
                return None
            raise

    async def past_orders(self, limit: int) -> list[dict]:
        """Placed orders, newest first, as the order list gives them."""
        data = await self._get("orders", auth=True, **{"order[createdAt]": "desc",
                                                       "itemsPerPage": limit + 5, "page": 1})
        orders = data.get("hydra:member", [])
        return [o for o in orders if o.get("checkoutCompletedAt")
                and o.get("state") not in ("cart", "cancelled")][:limit]

    async def past_order(self, order: dict) -> dict:
        """A placed order with its items. These no longer change, so cache them."""
        if order.get("items"):
            return order
        token = order.get("tokenValue")
        key = ("order", token)
        if (full := self._cache.get(key)) is None:
            full = await self._get(f"orders/{token}", auth=True)
            self._cache.set(key, full, DAY)
        return full

    async def purchases(self) -> dict[str, dict]:
        """product code -> {"times", "last"} over the most recent orders."""
        if (found := self._cache.get("purchases")) is not None:
            return found
        orders = await self.past_orders(PURCHASE_ORDERS)
        full = await asyncio.gather(*(self.past_order(o) for o in orders))
        found = {}
        for order in full:  # newest first, so the first sighting is the latest purchase
            when = (order.get("checkoutCompletedAt") or "")[:10]
            for code in {_item_code(i) for i in order.get("items", [])} - {None}:
                seen = found.setdefault(code, {"times": 0, "last": when})
                seen["times"] += 1
        self._cache.set("purchases", found, HISTORY_TTL)
        return found

    async def _create_cart(self, store: str) -> dict:
        location = ((await self.store(store)).get("location") or {}).get("code")
        if not location:
            raise TommyError(f"Store {store!r} has no pickup location. {STORE_HELP}")
        resp = await self._call("POST", "orders", auth=True, params={"channelCode": store},
                                body={"shippingMethodCode": PICKUP,
                                      "collectionLocationCode": location})
        return resp.json()

    async def set_cart(self, wanted: dict[str, float]) -> tuple[dict | None, list[dict]]:
        """Set total quantities (product code -> kg or pieces; 0 removes) in the open cart.

        Every product is looked up before the first change, so an unknown one means
        nothing is changed. After that, one refused product (usually out of stock)
        does not stop the rest. Returns (updated cart, per-item results).
        """
        async with self._cart_lock:
            order = await self.current_order()
            lines = {_item_code(i): i for i in (order or {}).get("items", [])}
            store = order_store(order) or self.default_store
            sizes = await self._sizes_for(wanted, lines, store)

            if order is None and any(wanted.values()):
                if not self.default_store:
                    raise TommyError(f"Nothing was changed: there is no cart yet. {STORE_HELP}")
                order = await self._create_cart(self.default_store)
                store = self.default_store
            if order is None:
                return None, [{"code": code, "quantity": 0, "status": "not_in_cart"}
                              for code in wanted]

            token = order["tokenValue"]
            results = []
            for code, quantity in wanted.items():
                unit, step, minimum, available = sizes[code]
                amount = round_amount(quantity, step, minimum)
                res: dict[str, Any] = {"code": code, "quantity": amount}
                if amount and not available and code not in lines:
                    res.update(status="error", detail="not available at this store")
                    results.append(res)
                    continue
                try:
                    res["status"] = await self._set_line(token, code, lines.get(code), unit,
                                                         amount)
                except AuthError:
                    raise
                except TommyError as exc:
                    res.update(status="error", detail=str(exc))
                results.append(res)

            try:
                order = await self._get(f"orders/{token}", auth=True)
            except TommyError as exc:
                raise TommyError("The cart was probably changed, but reading it back failed "
                                 f"({exc}). Check with view_cart.") from exc

        after = {_item_code(i): i for i in order.get("items", [])}
        for res in results:
            now = item_amount(after.get(res["code"]))
            if res["status"] != "error" and not math.isclose(now, res["quantity"]):
                res.update(status="error", detail="the change did not stick; possibly out of "
                                                  "stock at this store")
            if res["status"] == "error":
                res["quantity"] = now
        return order, results

    async def _sizes_for(self, wanted: dict[str, float], lines: dict[str | None, dict],
                         store: str | None) -> dict[str, tuple[str, float, float, bool]]:
        """code -> (unit, step, minimum, available). Raises if any product is unknown."""
        async def look_up(code: str):
            if wanted[code] == 0 and code not in lines:
                return ("kom", 1.0, 0.0, True)  # not in the cart and not wanted
            try:
                product = await self.product(code, store)
            except AuthError:
                raise
            except TommyError as exc:
                if code in lines:  # still in the cart, so the cart knows enough
                    return _sizes(lines[code].get("variant") or {}, None)
                return exc
            return _sizes(_variant(product), product.get("currentChannel"))

        found = dict(zip(wanted, await asyncio.gather(*(look_up(c) for c in wanted))))
        bad = [f"{code} ({size})" for code, size in found.items()
               if isinstance(size, TommyError)]
        if bad:
            raise TommyError("Nothing was changed. Could not look up product code "
                             + ", ".join(bad))
        return found

    async def _set_line(self, token: str, code: str, line: dict | None, unit: str,
                        amount: float) -> str:
        items = f"orders/{token}/items"
        if amount == 0:
            if not line:
                return "not_in_cart"
            await self._call("DELETE", f"{items}/{line['id']}", auth=True)
            return "removed"
        if line and math.isclose(item_amount(line), amount):
            return "unchanged"
        body: dict[str, Any] = {"productVariantCode": code}
        body |= {"quantity": 1, "weight": amount} if unit == "kg" else {"quantity": int(amount)}
        if not line:
            await self._call("PATCH", items, auth=True, body=body)
            return "added"
        await self._call("PATCH", f"{items}/{line['id']}", auth=True, body=body)
        return "updated"


# -- Helpers ----------------------------------------------------------------

def _expiry(token: str) -> float:
    """When a JWT runs out (unix time); half an hour from now if it can't be read."""
    try:
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return float(claims["exp"])
    except (IndexError, KeyError, TypeError, ValueError):
        return time.time() + 30 * 60


def _error_text(resp: httpx.Response) -> str:
    """The shop's own message, without the HTML or stack traces."""
    try:
        body = resp.json()
    except ValueError:
        return ""
    if not isinstance(body, dict):
        return ""
    violations = body.get("violations")
    if isinstance(violations, list) and violations:
        return "; ".join(str(v.get("message")) for v in violations if isinstance(v, dict))[:300]
    return str(body.get("hydra:description") or body.get("detail") or body.get("message")
               or "")[:300]


def _code(value: Any) -> str | None:
    """A code from an object with a code, or from an API path like /channels/<code>."""
    if isinstance(value, dict):
        return value.get("code")
    if isinstance(value, str) and value:
        return value.rstrip("/").rsplit("/", 1)[-1]
    return None


def _variant(product: dict) -> dict:
    variants = product.get("variants") or [{}]
    return variants[0] if isinstance(variants[0], dict) else {}


def _sizes(variant: dict, channel: dict | None) -> tuple[str, float, float, bool]:
    unit = "kg" if variant.get("sellingUnit") == "kg" else "kom"
    try:
        step = float(variant.get("quantityStep") or 0)
        minimum = float(variant.get("quantityMin") or 0)
    except (TypeError, ValueError):
        step = minimum = 0.0
    if unit == "kom" or step <= 0:
        step = 1.0  # some products report a step of 0
    channel = channel or {}
    available = channel.get("productIncluded") is not False \
        and channel.get("productAvailable") is not False
    return unit, step, minimum, available


def round_amount(wanted: float, step: float, minimum: float = 0.0) -> float:
    """Nearest whole number of steps, halves up; anything above 0 buys at least the minimum."""
    if wanted <= 0:
        return 0
    amount = round(max(1, math.floor(round(wanted / step, 6) + 0.5)) * step, 3)
    return max(amount, minimum)


def order_store(order: dict | None) -> str | None:
    return _code((order or {}).get("channel"))


def _item_code(item: dict) -> str | None:
    variant = item.get("variant")
    if isinstance(variant, dict):
        return variant.get("code") or _code(variant.get("product"))
    return _code(variant)


def item_amount(item: dict | None) -> float:
    """What a cart line holds, in its own unit: kg for weighed products, else pieces."""
    if not item:
        return 0
    variant = item.get("variant") if isinstance(item.get("variant"), dict) else {}
    if variant.get("sellingUnit") == "kg" or item.get("weight"):
        return float(item.get("weight") or 0)
    return float(item.get("quantity") or 0)


def euro(cents: Any) -> str | None:
    if cents is None:
        return None
    return f"{cents / 100:.2f} €".replace(".", ",")


def summarize_product(product: dict) -> dict:
    """Compact product for tool output. Optional fields are left out when empty."""
    variant = _variant(product)
    unit, step, _, available = _sizes(variant, product.get("currentChannel"))
    price = euro(variant.get("price"))
    per = variant.get("pricePerUnit") or {}
    unit_price = (f"{euro(per['current'])}/{per['unit']}"
                  if per.get("current") is not None and per.get("unit") else None)
    if unit_price == f"{price}/{unit}":
        unit_price = None
    discount = variant.get("discountPercentage")
    item = {
        "code": variant.get("code") or product.get("code"),
        "name": product.get("name"),
        "brand": product.get("brand"),
        "price": price,
        "unit": unit,
        "unit_price": unit_price,
        "quantity_step": step if unit == "kg" and step != 1 else None,
        "deal": f"-{discount} %" if discount else None,
        "old_price": euro(variant.get("originalPrice")) if discount else None,
        "lowest_price_30d": euro(variant.get("lowestRecentPrice")) if discount else None,
        "valid_until": (variant.get("discountValidUntil") or "")[:10] or None
        if discount else None,
        "unavailable": None if available else True,
    }
    return {k: v for k, v in item.items() if v is not None}


def summarize_order(order: dict | None) -> dict:
    """Compact cart or order for tool output, with quantities in kg or pieces."""
    order = order or {}
    items = []
    for item in order.get("items", []):
        variant = item.get("variant") if isinstance(item.get("variant"), dict) else {}
        product = variant.get("product") if isinstance(variant.get("product"), dict) else {}
        weighed = variant.get("sellingUnit") == "kg" or bool(item.get("weight"))
        items.append({
            "code": _item_code(item),
            "name": item.get("productName") or product.get("name"),
            "quantity": item_amount(item),
            "unit": "kg" if weighed else "kom",
            "price": euro(item.get("unitPrice")),
            "total": euro(item.get("total")),
        })
    channel = order.get("channel")
    summary = {
        "store": channel.get("name") if isinstance(channel, dict) else _code(channel),
        "pickup_or_delivery": None if "isDelivery" not in order
        else ("delivery" if order["isDelivery"] else "pickup"),
        "items_total": euro(order.get("itemsTotal")),
        "packaging_fee": euro(order.get("packagingFeeTotal") or None),
        "shipping": euro(order.get("shippingTotal") or None),
        "total": euro(order.get("total") or 0),
        "minimum_order": euro(order.get("minimumOrderAmount"))
        if order.get("isMinimumOrderAmountSatisfied") is False else None,
        "items": items,
    }
    return {k: v for k, v in summary.items() if v is not None}
