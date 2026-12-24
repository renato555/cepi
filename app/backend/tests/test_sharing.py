"""Sharing: who can read a recipe and its photo, links and copies."""

import logging

import pytest
from fastapi.testclient import TestClient
from helpers import live_together, make_recipe, move_out, signed_in_client
from sqlalchemy import func, select, update

from cepi_api import db
from cepi_api.main import app
from cepi_api.models import Recipe, RecipeLink, User

PHOTO = ("image/jpeg", b"a photo")
TOAST = {
    "language": "en",
    "title": "Toast",
    "servings": 1,
    "prep_minutes": 0,
    "cook_minutes": 5,
    "ingredients": [{"item": "bread"}],
    "instructions": ["Toast it."],
}


@pytest.fixture
def stew(ana: User) -> Recipe:
    return make_recipe(
        ana,
        "stew",
        photo=PHOTO,
        ingredients=[
            {"item": "bean", "amount": 400, "amount_max": 500, "unit": "g", "note": "soaked"},
            {"group": "To serve", "items": [{"item": "basil", "optional": True}]},
        ],
        notes=["Keeps for a day."],
        meals=["lunch", "dinner"],
    )


def turn_on_link(owner: User, recipe: Recipe) -> str:
    """Returns the link's address in the API."""
    response = signed_in_client(owner).post(f"/api/recipes/{recipe.id}/sharing/link")
    assert response.status_code == 200, response.text
    link = response.json()["link"]
    assert link.startswith("http://localhost/shared/")
    return link.replace("http://localhost/shared/", "/api/shared/")


def count(model: type) -> int:
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(model)) or 0


def statuses(client: TestClient, recipe: Recipe) -> tuple[int, int]:
    """What the client gets for the recipe and for its photo."""
    return (
        client.get(f"/api/recipes/{recipe.address}").status_code,
        client.get(f"/api/recipes/{recipe.id}/image").status_code,
    )


# --- who can read it ------------------------------------------------------------------------------


def test_only_the_household_reads_it_without_a_link(ana: User, ben: User, stew: Recipe) -> None:
    link = turn_on_link(ana, stew)
    client = signed_in_client(ben)
    # Having a link doesn't open the recipe's own page.
    assert client.get(link).status_code == 200
    assert statuses(client, stew) == (404, 404)
    assert client.get("/api/recipes").json() == client.get("/api/ingredient-items").json() == []
    assert client.post(f"/api/recipes/{stew.id}/copy").status_code == 404
    assert statuses(TestClient(app), stew) == (401, 401)

    live_together(ana, ben)
    assert statuses(client, stew) == (200, 200)


def test_a_recipe_cant_be_shared_by_email_address(ana: User, ben: User, stew: Recipe) -> None:
    client = signed_in_client(ana)
    url = f"/api/recipes/{stew.id}/sharing"
    body = {"email": ben.email}
    assert client.post(f"{url}/people", json=body).status_code == 404
    assert client.get("/api/shared-with-me").status_code == 404
    assert client.get(url).json() == {"link": None, "public": False}
    assert statuses(signed_in_client(ben), stew) == (404, 404)


def test_a_reader_cannot_change_or_share(ana: User, ben: User, stew: Recipe) -> None:
    link = turn_on_link(ana, stew)
    client = signed_in_client(ben)
    before = signed_in_client(ana).get(f"/api/recipes/{stew.address}").json()

    url = f"/api/recipes/{stew.id}"
    for response in (
        client.put(url, json=TOAST),
        client.delete(url),
        client.delete(f"{url}/image"),
        client.get(f"{url}/sharing"),
        client.post(f"{url}/sharing/link"),
        client.delete(f"{url}/sharing/link"),
    ):
        assert response.status_code == 404, response.request.url
        assert "ana@" not in response.text
    # A photo is checked before the recipe is looked up.
    assert client.put(f"{url}/image", content=b"x").status_code == 422

    assert signed_in_client(ana).get(f"/api/recipes/{stew.address}").json() == before
    assert TestClient(app).get(link).status_code == 200


def test_sharing_needs_a_session(ana: User, stew: Recipe) -> None:
    nobody = TestClient(app)
    url = f"/api/recipes/{stew.id}"
    for response in (
        nobody.get(f"{url}/sharing"),
        nobody.post(f"{url}/sharing/link"),
        nobody.delete(f"{url}/sharing/link"),
        nobody.post(f"{url}/copy"),
    ):
        assert response.status_code == 401
    assert count(RecipeLink) == 0


# --- by link --------------------------------------------------------------------------------------


def test_a_link_opens_the_recipe_and_photo_without_signing_in(ana: User, stew: Recipe) -> None:
    link = turn_on_link(ana, stew)
    assert len(link.removeprefix("/api/shared/")) >= 43

    response = TestClient(app).get(link)

    assert response.status_code == 200
    assert response.headers["x-robots-tag"] == "noindex"
    body = response.json()
    own = signed_in_client(ana).get(f"/api/recipes/{stew.address}").json()
    # Everything the recipe says, and nothing that leads anywhere else.
    assert set(body) == set(own) - {"id", "address", "mine", "photo_generation", "meals"}
    assert body == {field: own[field] for field in body} | {"image_url": body["image_url"]}
    assert body["owner_name"] == "ana"
    for private in ("ana@example.com", str(stew.id), str(ana.id), stew.code):
        assert private not in response.text

    photo = TestClient(app).get(body["image_url"])
    assert (photo.status_code, photo.content) == (200, PHOTO[1])
    assert photo.headers["cache-control"].startswith("private")
    assert photo.headers["x-robots-tag"] == "noindex"


@pytest.mark.parametrize("name", [None, "", "ana@example.com"])
def test_an_owner_without_a_name_stays_unnamed(ana: User, stew: Recipe, name: str | None) -> None:
    link = turn_on_link(ana, stew)
    with db.new_session() as s:
        s.execute(update(User).values(name=name))
        s.commit()
    response = TestClient(app).get(link)
    assert response.json()["owner_name"] is None
    assert "@" not in response.text


def test_a_link_stays_the_same_until_it_is_turned_off(ana: User, stew: Recipe) -> None:
    first = turn_on_link(ana, stew)
    assert turn_on_link(ana, stew) == first
    nobody = TestClient(app)
    photo = nobody.get(first).json()["image_url"]
    etag = nobody.get(photo).headers["etag"]

    off = signed_in_client(ana).delete(f"/api/recipes/{stew.id}/sharing/link")

    assert off.json() == {"link": None, "public": False}
    missing = nobody.get("/api/shared/no-such-token")
    for url in (first, photo):
        response = nobody.get(url, headers={"If-None-Match": etag})
        assert (response.status_code, response.json()) == (404, missing.json())
    assert missing.status_code == 404
    assert signed_in_client(ana).post(f"{first}/copy").status_code == 404

    second = turn_on_link(ana, stew)
    assert second != first
    assert nobody.get(first).status_code == 404
    assert nobody.get(second).status_code == 200


def test_wrong_tokens_are_404(ana: User, stew: Recipe) -> None:
    token = turn_on_link(ana, stew).removeprefix("/api/shared/")
    for wrong in (token[:-1], token.swapcase(), stew.code, str(stew.id), "%00", "%25"):
        assert TestClient(app).get(f"/api/shared/{wrong}").status_code == 404, wrong
        assert TestClient(app).get(f"/api/shared/{wrong}/image").status_code == 404, wrong


def test_deleting_the_recipe_ends_sharing(ana: User, stew: Recipe) -> None:
    link = turn_on_link(ana, stew)
    assert signed_in_client(ana).delete(f"/api/recipes/{stew.id}").status_code == 204
    assert TestClient(app).get(link).status_code == 404
    assert count(RecipeLink) == 0


def test_tokens_stay_out_of_the_access_log(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    log = logging.getLogger("uvicorn.access")
    monkeypatch.setattr(log, "disabled", False)  # Alembic's logging setup turns it off in tests
    line = '%s - "%s %s HTTP/%s" %d'
    with caplog.at_level(logging.INFO, "uvicorn.access"):
        for path in (
            "/api/shared/SECRET-to_ken",
            "/api/shared/SECRET-to_ken/image?v=1",
            "/api/auth/google/login?next=%2Fshared%2FSECRET-to_ken",
            "/api/auth/google/login?next=/shared/SECRET-to_ken&x=1",
        ):
            log.info(line, "127.0.0.1:1", "GET", path, "1.1", 200)
        log.info(line, "127.0.0.1:1", "GET", "/api/recipes", "1.1", 200)
    assert "SECRET" not in caplog.text
    assert "/api/shared/[token]/image?v=1" in caplog.text
    assert "/api/recipes" in caplog.text


# --- copies ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("way", ["household", "link"])
def test_a_copy_is_the_readers_own_and_stands_alone(
    ana: User, ben: User, stew: Recipe, way: str
) -> None:
    if way == "household":
        live_together(ana, ben)
        url = f"/api/recipes/{stew.id}/copy"
    else:
        url = f"{turn_on_link(ana, stew)}/copy"
    anas, bens = signed_in_client(ana), signed_in_client(ben)
    original = anas.get(f"/api/recipes/{stew.address}").json()

    response = bens.post(url)

    assert response.status_code == 201
    copy = response.json()
    assert (copy["mine"], copy["owner_name"]) == (True, "ben")
    its_own = {"id", "address", "mine", "owner_name", "image_url"}
    assert {k: v for k, v in copy.items() if k not in its_own} == {
        k: v for k, v in original.items() if k not in its_own
    }
    assert copy["id"] != original["id"] and copy["address"] != original["address"]
    assert bens.get(copy["image_url"]).content == PHOTO[1]
    if way == "household":
        move_out(ben)
    assert [card["id"] for card in bens.get("/api/recipes").json()] == [copy["id"]]

    # Changes on either side stay there, and so does the end of sharing.
    assert bens.put(f"/api/recipes/{copy['id']}", json=TOAST).status_code == 200
    assert bens.delete(f"/api/recipes/{copy['id']}/image").status_code == 204
    assert anas.get(f"/api/recipes/{stew.address}").json() == original
    assert anas.get(original["image_url"]).content == PHOTO[1]
    changed = bens.get(f"/api/recipes/{copy['address']}").json()
    assert anas.delete(f"/api/recipes/{stew.id}").status_code == 204
    assert bens.get(f"/api/recipes/{copy['address']}").json() == changed
    assert anas.get(f"/api/recipes/{copy['address']}").status_code == 404


def test_copying_from_a_link_needs_signing_in(ana: User, stew: Recipe) -> None:
    link = turn_on_link(ana, stew)
    assert TestClient(app).post(f"{link}/copy").status_code == 401
    assert count(Recipe) == 1
