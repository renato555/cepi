"""A made-up Konzum: same shapes as the real pages and API, invented products."""

import json
import re

import httpx

PRODUCTS = {
    1: {"name": "Paprika crvena", "price": "4,29 €", "unit": "kg", "step": "0.5",
        "extra": "<div>Cijena za j.m.: <strong>4,29 €/kg</strong></div>"},
    2: {"name": "Mlijeko 1 l", "price": "0,94 €", "unit": "kom", "step": "1.0",
        "extra": "<div>Cijena za j.m.: <strong>0,94 €/l</strong></div>"},
    3: {"name": "Pileći file 500 g", "price": "4,99 €", "unit": "kom", "step": "1.0",
        "badges": ["AKCIJA -25%", "!"],
        "extra": "<div>Cijena za j.m.: <strong>9,98 €/kg</strong></div>"
                 "<div>NC 30 dana: <strong>6,35 €/kom</strong></div>"
                 "<div>Uz MultiPlusCard <strong>-20%</strong></div>"
                 "<div>Vrijedi do: 27.12.2026</div>"},
    5: {"name": "Rasprodano", "price": "1,00 €", "unit": "kom", "step": "1.0", "extra": "",
        "class": "out-of-stock"},
    4: {"name": "Češnjak", "price": "3,99 €", "unit": "kg", "step": "0.25", "extra": ""},
}
OUT_OF_STOCK = {4}


def card(vid: int) -> str:
    p = PRODUCTS[vid]
    badges = "".join(f'<span class="badge"> {b}</span>' for b in p.get("badges", []))
    return f"""<article class="product-item product-default {p.get('class', '')}">
      <div data-ga-type="productImpression" data-ga-name="{p['name']}"
           data-ga-price="{p['price']}" data-ga-quantitystep="{p['step']}"></div>
      <div class="badge-wrapper">{badges}</div>{p['extra']}
      <input class="js-input" data-unit="{p['unit']}" />
      <button class="btn-add-to-cart" data-id="{vid}">Dodaj</button></article>"""


def page(vids, more=False) -> str:
    cats = "".join(f'<div>\n  <input name="filters[Kategorije][]" value="{i}"/>\n  <span> </span>'
                   f'<a>\n {name} </a>\n </div>'
                   for i, name in ((10, "Meso i riba"), (11, "Pića")))
    nav = '<ul class="pagination"><li><a rel="next" href="#">2</a></li></ul>' if more else ""
    return f"<html>{cats}{''.join(card(v) for v in vids)}{nav}</html>"


class FakeShop:
    def __init__(self, cart: dict[int, int] | None = None, search=(1, 2, 3)):
        self.cart = cart            # variant_id -> steps; None means no open cart
        self.search = list(search)
        self.past = [("R2", "2026-09-01T10:00:00", [3]), ("R1", "2026-08-01T10:00:00", [2, 3])]
        self.ignore_writes = False  # accept a change but don't apply it
        self.requests: list[httpx.Request] = []
        self.transport = httpx.MockTransport(self.handle)

    def calls(self, method: str = "", path: str = "") -> list[httpx.Request]:
        return [r for r in self.requests if method in ("", r.method) and path in r.url.path]

    @property
    def writes(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.method != "GET"]

    def _line(self, vid: int, steps: int) -> dict:
        p = PRODUCTS[vid]
        return {"id": 100 + vid, "variant_id": vid, "quantity": steps,
                "display_price": p["price"], "display_total": "1,00 €",
                "variant": {"name": p["name"], "quantity_step": p["step"]}}

    def _cart(self) -> dict:
        return {"number": "CART", "state": "cart", "completed_at": None, "display_total": "5,00 €",
                "line_items": [self._line(v, q) for v, q in self.cart.items()]}

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path, method = request.url.path, request.method
        if path == "/web/search":
            return httpx.Response(200, text=page(self.search, more=True))
        if path == "/web/posebne-ponude":
            return httpx.Response(200, text=page([3]))
        if request.headers.get("X-Spree-Token") != "good":
            return httpx.Response(401, json={"error": "Invalid API key"})
        path = path.removeprefix("/web/api/v1")

        if path == "/orders/current":
            return httpx.Response(200, json=self._cart()) if self.cart is not None \
                else httpx.Response(204)
        if path == "/orders" and method == "POST":
            self.cart = {}
            return httpx.Response(201, json=self._cart())
        if path == "/orders/mine":
            orders = [{"number": n, "completed_at": at, "state": "complete", "total": "9.0"}
                      for n, at, _ in self.past]
            return httpx.Response(200, json={"orders": orders + [
                {"number": "CART", "completed_at": None, "state": "cart"}]})
        if path == "/orders/CART":
            return httpx.Response(200, json=self._cart())
        for number, at, vids in self.past:
            if path == f"/orders/{number}":
                return httpx.Response(200, json={
                    "number": number, "completed_at": at, "display_total": "9,00 €",
                    "line_items": [self._line(v, 2) for v in vids]})
        if match := re.fullmatch(r"/variants/(\d+)", path):
            vid = int(match[1])
            if vid not in PRODUCTS:
                return httpx.Response(404, json={"error": "Not found"})
            return httpx.Response(200, json={"id": vid, "quantity_step": PRODUCTS[vid]["step"]})
        if path.startswith("/orders/CART/line_items"):
            return self._change(request, path)
        return httpx.Response(404, text="<html>no such page</html>")

    def _change(self, request: httpx.Request, path: str) -> httpx.Response:
        if request.method == "DELETE":
            self.cart.pop(int(path.rsplit("/", 1)[1]) - 100)
            return httpx.Response(204)
        line = json.loads(request.content)["line_item"]
        vid = line.get("variant_id") or int(path.rsplit("/", 1)[1]) - 100
        if vid in OUT_OF_STOCK:
            return httpx.Response(422, json={"errors": {"quantity": ["nije dostupna"]}})
        if not self.ignore_writes:
            self.cart[vid] = line["quantity"]
        return httpx.Response(201, json={})
