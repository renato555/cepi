"""Public recipes: who publishes them, and what everyone gets."""

import pytest
from fastapi.testclient import TestClient
from helpers import make_recipe, signed_in_client
from sqlalchemy import text

from cepi_api import config, db
from cepi_api.main import app
from cepi_api.models import Recipe, User

PHOTO = ("image/jpeg", b"a photo")


@pytest.fixture
def stew(ana: User) -> Recipe:
    lines = [{"item": "bean", "amount": 400, "unit": "g"}]
    return make_recipe(ana, "stew", photo=PHOTO, ingredients=lines, meals=["dinner"])


def sharing(user: User, method: str, recipe: Recipe, path: str = "/public") -> dict:
    response = signed_in_client(user).request(method, f"/api/recipes/{recipe.id}/sharing{path}")
    assert response.status_code == 200, response.text
    return response.json()


def listed(client: TestClient) -> list[str]:
    response = client.get("/api/public")
    assert response.status_code == 200, response.text
    return [card["title"] for card in response.json()]


def test_anyone_reads_a_public_recipe_and_not_whose_it_is(ana: User, stew: Recipe) -> None:
    visitor = TestClient(app)
    url = f"/api/public/{stew.address}"
    assert listed(visitor) == []
    assert visitor.get(url).status_code == visitor.get(f"{url}/image").status_code == 404

    assert sharing(ana, "PUT", stew) == {"link": None, "public": True}
    [card] = visitor.get("/api/public").json()
    recipe = visitor.get(url).json()
    for found in (card, recipe):
        assert (found["address"], found["meals"]) == (stew.address, ["dinner"])
        assert visitor.get(found["image_url"]).content == PHOTO[1]
        assert not {"id", "mine", "owner_name"} & found.keys()
        assert "ana" not in str(found).lower()
    assert recipe["ingredients"][0]["item"] == "bean"
    # Its own page stays the household's.
    assert visitor.get(f"/api/recipes/{stew.address}").status_code == 401

    assert sharing(ana, "DELETE", stew) == {"link": None, "public": False}
    assert listed(visitor) == []
    assert visitor.get(url).status_code == visitor.get(f"{url}/image").status_code == 404


def test_the_newest_comes_first_and_publishing_again_changes_nothing(ana: User) -> None:
    recipes = [make_recipe(ana, name) for name in ("one", "two")]
    for recipe in [*recipes, recipes[0]]:
        sharing(ana, "PUT", recipe)
    assert listed(TestClient(app)) == ["Two", "One"]


def test_only_publishers_publish_and_only_their_own(
    ana: User, ben: User, stew: Recipe, monkeypatch: pytest.MonkeyPatch
) -> None:
    bens = make_recipe(ben, "toast")
    assert sharing(ben, "GET", bens, "") == {"link": None, "public": None}
    client = signed_in_client(ben)
    assert client.put(f"/api/recipes/{bens.id}/sharing/public").status_code == 403
    assert client.put(f"/api/recipes/{stew.id}/sharing/public").status_code == 404
    publisher = signed_in_client(ana)
    assert publisher.put(f"/api/recipes/{bens.id}/sharing/public").status_code == 404
    assert TestClient(app).put(f"/api/recipes/{stew.id}/sharing/public").status_code == 401
    assert listed(client) == []

    # Someone who was a publisher can still unpublish theirs.
    sharing(ana, "PUT", stew)
    monkeypatch.setattr(config.get_settings(), "recipe_publishers", "")
    assert sharing(ana, "GET", stew, "")["public"] is True
    assert sharing(ana, "DELETE", stew)["public"] is None


def test_a_copy_is_the_readers_own_and_not_public(ana: User, ben: User, stew: Recipe) -> None:
    sharing(ana, "PUT", stew)
    url = f"/api/public/{stew.address}/copy"
    assert TestClient(app).post(url).status_code == 401
    client = signed_in_client(ben)
    copied = client.post(url)
    assert copied.status_code == 201
    assert (copied.json()["mine"], copied.json()["meals"]) == (True, ["dinner"])
    assert copied.json()["address"] != stew.address
    assert listed(client) == ["Stew"]

    sharing(ana, "DELETE", stew)
    assert client.post(url).status_code == 404
    assert client.get(f"/api/recipes/{copied.json()['address']}").status_code == 200


def test_a_change_shows_at_once(ana: User, stew: Recipe) -> None:
    sharing(ana, "PUT", stew)
    with db.get_engine().begin() as c:
        c.execute(text("UPDATE recipes SET title = 'Bean stew'"))
    assert listed(TestClient(app)) == ["Bean stew"]
