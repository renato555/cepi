"""A made-up Tommy: same shapes as the real API, invented products and stores."""

import base64
import json
import time

import httpx

API = "/api/v2/shop/"
REFRESH_PATH = "/shop-api/token/refresh"

PRODUCTS = {
    "100": {"name": "Mlijeko 1 L", "unit": "item", "price": 129,
            "per": {"current": 129, "unit": "l"}, "taxon": "mlijeko"},
    "200": {"name": "Banana", "unit": "kg", "price": 145, "step": 0.5, "min": 0.5,
            "per": {"current": 145, "unit": "kg"}, "taxon": "voce"},
    "300": {"name": "Pileći file 400 g", "unit": "item", "price": 529, "original": 699,
            "discount": 24, "lowest": 699, "until": "2026-12-24T00:00:00+01:00",
            "per": {"current": 1323, "unit": "kg"}, "taxon": "piletina"},
    "310": {"name": "Pureći file", "unit": "item", "price": 800, "original": 900,
            "discount": 11, "lowest": 900, "until": "2026-12-24T00:00:00+01:00",
            "per": {"current": 1600, "unit": "kg"}, "taxon": "piletina"},
    "330": {"name": "Pileća jetra", "unit": "item", "price": 179, "original": 255,
            "discount": 29, "lowest": 255, "until": "2026-12-24T00:00:00+01:00",
            "available": False, "taxon": "piletina"},
    "320": {"name": "Mljeveno meso", "unit": "item", "price": 500,
            "per": {"current": 1000, "unit": "kg"}, "taxon": "meso"},
    "400": {"name": "Rasprodano", "unit": "item", "price": 100, "available": False,
            "taxon": "mlijeko"},
}
TAXONS = [
    {"code": "meso", "name": "Meso", "children": [
        {"code": "piletina", "name": "Piletina i puretina", "children": []}]},
    {"code": "mlijecno", "name": "Mliječni proizvodi i jaja", "children": [
        {"code": "mlijeko", "name": "Mlijeko", "children": []}]},
    {"code": "voce", "name": "Voće i povrće", "children": []},
]
UNDER = {"meso": {"meso", "piletina"}, "mlijecno": {"mlijecno", "mlijeko"}}
STORES = {
    "s-zagreb": {"name": "Tommy Zagreb", "city": "Zagreb", "location": "L-ZG", "pickup": True},
    "s-split": {"name": "Tommy Split", "city": "Split", "location": "L-ST", "pickup": True},
}


def jwt(lifetime: float) -> str:
    def part(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")
    now = time.time()
    return f"{part({'alg': 'none'})}.{part({'iat': now, 'exp': now + lifetime, 'n': now})}.sig"


def product(code: str) -> dict:
    p = PRODUCTS[code]
    variant = {"code": code, "sellingUnit": p["unit"], "quantityStep": p.get("step", 1),
               "quantityMin": p.get("min", 1), "price": p["price"],
               "originalPrice": p.get("original", p["price"]),
               "discountPercentage": p.get("discount"), "lowestRecentPrice": p.get("lowest"),
               "discountValidUntil": p.get("until"), "pricePerUnit": p.get("per")}
    return {"@id": f"{API}products/{code}", "code": code, "name": p["name"], "brand": "Fake",
            "variants": [variant],
            "currentChannel": {"productIncluded": True,
                               "productAvailable": p.get("available", True)}}


def store(code: str) -> dict:
    s = STORES[code]
    return {"code": code, "name": s["name"], "address": {"street": "Ulica 1", "city": s["city"]},
            "location": {"code": s["location"]},
            "features": [{"code": "order-pickup"}] if s["pickup"] else []}


class FakeShop:
    def __init__(self, cart: dict[str, float] | None = None, cart_store: str = "s-zagreb",
                 search=("100", "200", "300")):
        self.cart = cart            # code -> pieces or kg; None means no open cart
        self.cart_store = cart_store
        self.search = list(search)
        self.past = [("P2", "2026-09-01T10:00:00+02:00", ["300"]),
                     ("P1", "2026-08-01T10:00:00+02:00", ["100", "300"])]
        self.access_lifetime = 3600
        self.access = None
        self.refuse: set[str] = set()  # products the shop refuses to add
        self.ignore_writes = False     # accept a change but don't apply it
        self.requests: list[httpx.Request] = []
        self.transport = httpx.MockTransport(self.handle)

    def calls(self, method: str = "", path: str = "") -> list[httpx.Request]:
        return [r for r in self.requests if method in ("", r.method) and path in r.url.path]

    @property
    def writes(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.method != "GET" and r.url.path != REFRESH_PATH]

    def _item(self, code: str, amount: float) -> dict:
        p = PRODUCTS[code]
        weighed = p["unit"] == "kg"
        return {"id": int(code) * 10, "productName": p["name"],
                "quantity": 1 if weighed else amount, "weight": amount if weighed else None,
                "unitPrice": p["price"], "total": round(p["price"] * amount),
                "variant": {"code": code, "sellingUnit": p["unit"], "price": p["price"],
                            "product": {"code": code, "name": p["name"]}}}

    def _order(self, token: str, items: list[dict], completed: str | None = None) -> dict:
        total = sum(i["total"] for i in items)
        return {"tokenValue": token, "number": token if completed else None,
                "state": "new" if completed else "cart", "checkoutCompletedAt": completed,
                "channel": {"code": self.cart_store, "name": STORES[self.cart_store]["name"]},
                "isDelivery": False, "itemsTotal": total, "packagingFeeTotal": 50,
                "shippingTotal": 0, "total": total + 50, "items": items}

    def _cart(self) -> dict:
        return self._order("CART", [self._item(c, a) for c, a in self.cart.items()])

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path, method, q = request.url.path, request.method, request.url.params
        if path == REFRESH_PATH:
            if json.loads(request.content).get("refresh_token") != "good":
                return httpx.Response(401, json={"code": 401, "message": "Invalid token"})
            self.access = jwt(self.access_lifetime)
            return httpx.Response(200, json={"token": self.access, "refresh_token": "good"})
        path = path.removeprefix(API)

        if path == "search":
            return self._list([product(c) for c in self.search], total=99)
        if path == "taxons":
            return self._list(TAXONS)
        if path == "products":
            under = UNDER.get(q["taxonCode"], {q["taxonCode"]})
            return self._list([product(c) for c, p in PRODUCTS.items() if p["taxon"] in under])
        if path.startswith("products/"):
            code = path.split("/")[1]
            return httpx.Response(200, json=product(code)) if code in PRODUCTS \
                else httpx.Response(404, json={"hydra:description": "Not Found"})
        if path == "channels":
            return self._list([store(c) for c in STORES])
        if path.startswith("channels/"):
            return httpx.Response(200, json=store(path.split("/")[1]))

        if not self.access or request.headers.get("Authorization") != f"Bearer {self.access}":
            return httpx.Response(401, json={"code": 401, "message": "Expired JWT Token"})
        if path == "me":
            return httpx.Response(200, json={"cartToken": "CART" if self.cart is not None
                                             else None})
        if path == "orders" and method == "GET":
            return self._list([self._order(n, [], at) for n, at, _ in self.past])
        if path == "orders" and method == "POST":
            self.cart, self.cart_store = {}, q["channelCode"]
            return httpx.Response(201, json=self._cart())
        if path == "orders/CART":
            return httpx.Response(200, json=self._cart())
        for number, at, codes in self.past:
            if path == f"orders/{number}":
                return httpx.Response(200, json=self._order(
                    number, [self._item(c, 2) for c in codes], at))
        if path.startswith("orders/CART/items"):
            return self._change(request, path)
        return httpx.Response(404, json={"hydra:description": "Not Found"})

    def _list(self, members: list, total: int | None = None) -> httpx.Response:
        return httpx.Response(200, json={"hydra:member": members,
                                         "hydra:totalItems": total or len(members),
                                         "hydra:view": {}})

    def _change(self, request: httpx.Request, path: str) -> httpx.Response:
        if request.method == "DELETE":
            self.cart.pop(str(int(path.rsplit("/", 1)[1]) // 10))
            return httpx.Response(200, json=self._cart())
        body = json.loads(request.content)
        code = body["productVariantCode"]
        if code in self.refuse:
            return httpx.Response(400, json={"hydra:description": "Proizvod nije dostupan"})
        if not self.ignore_writes:
            self.cart[code] = body["weight"] if PRODUCTS[code]["unit"] == "kg" \
                else body["quantity"]
        return httpx.Response(200, json=self._cart())
