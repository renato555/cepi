"""Sharing: who can read a recipe and its photo, with whom it is shared, links and copies."""

import logging
import uuid

import pytest
from fastapi.testclient import TestClient
from helpers import make_recipe, make_user, signed_in_client
from sqlalchemy import func, select, update

from cepi_api import db
from cepi_api.main import app
from cepi_api.models import Recipe, RecipeLink, RecipeShare, User

PHOTO = ("image/jpeg", b"a photo")
TOAST = {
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
    )


def share(owner: User, recipe: Recipe, email: str) -> dict:
    url = f"/api/recipes/{recipe.id}/sharing/people"
    response = signed_in_client(owner).post(url, json={"email": email})
    assert response.status_code == 200, response.text
    return response.json()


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


# --- with a person --------------------------------------------------------------------------------


def test_a_shared_recipe_is_readable_for_that_person_only(
    ana: User, ben: User, stew: Recipe
) -> None:
    cleo = make_user("cleo@example.com")
    make_recipe(ana, "another-secret")
    assert statuses(signed_in_client(ben), stew) == (404, 404)

    sharing = share(ana, stew, "  Ben@Example.com ")

    assert [person["email"] for person in sharing["people"]] == ["ben@example.com"]
    client = signed_in_client(ben)
    [card] = client.get("/api/shared-with-me").json()
    assert (card["id"], card["address"]) == (str(stew.id), stew.address)
    assert (card["title"], card["owner_name"]) == ("Stew", "ana")
    assert client.get(card["image_url"]).content == PHOTO[1]
    shown = client.get(f"/api/recipes/{stew.address}").json()
    assert (shown["mine"], shown["owner_name"]) == (False, "ana")
    assert "ana@example.com" not in str(shown) + str(card)

    # Not among their own, and nobody else gets anything.
    assert client.get("/api/recipes").json() == []
    assert client.get("/api/ingredient-items").json() == []
    assert statuses(signed_in_client(cleo), stew) == (404, 404)
    assert signed_in_client(cleo).get("/api/shared-with-me").json() == []
    assert signed_in_client(ana).get("/api/shared-with-me").json() == []
    assert statuses(TestClient(app), stew) == (401, 401)


def test_a_share_waits_for_someone_who_signs_in_later(ana: User, stew: Recipe) -> None:
    share(ana, stew, "dora@example.com")
    dora = make_user("Dora@Example.com")  # as Google writes it
    assert statuses(signed_in_client(dora), stew) == (200, 200)


def test_the_reader_sees_later_changes(ana: User, ben: User, stew: Recipe) -> None:
    share(ana, stew, "ben@example.com")
    signed_in_client(ana).put(f"/api/recipes/{stew.id}", json=TOAST)
    shown = signed_in_client(ben).get(f"/api/recipes/{stew.address}").json()
    assert shown["title"] == "Toast"


def test_sharing_twice_is_once(ana: User, stew: Recipe) -> None:
    share(ana, stew, "ben@example.com")
    assert len(share(ana, stew, "BEN@example.com")["people"]) == 1


@pytest.mark.parametrize(
    ("email", "message"),
    [
        ("ben", "This isn't an email address."),
        ("ben@example", "This isn't an email address."),
        ("a@b.c d@e.f", "This isn't an email address."),
        ("ben\x00@example.com", "This isn't an email address."),
        ("x" * 320 + "@example.com", "This isn't an email address."),
        ("Ana@example.com", "This is your own address; the recipe is already yours."),
    ],
)
def test_an_address_that_cannot_be_shared_with(
    ana: User, stew: Recipe, email: str, message: str
) -> None:
    url = f"/api/recipes/{stew.id}/sharing/people"
    response = signed_in_client(ana).post(url, json={"email": email})
    assert (response.status_code, response.json()) == (422, {"detail": message})
    assert count(RecipeShare) == 0


def test_the_owner_stops_sharing(ana: User, ben: User, stew: Recipe) -> None:
    [person] = share(ana, stew, "ben@example.com")["people"]
    client = signed_in_client(ben)
    etag = client.get(f"/api/recipes/{stew.id}/image").headers["etag"]
    url = f"/api/recipes/{stew.id}/sharing/people/{person['id']}"

    for _ in range(2):  # the second time it is already gone
        assert signed_in_client(ana).delete(url).json() == {"people": [], "link": None}

    assert statuses(client, stew) == (404, 404)
    cached = client.get(f"/api/recipes/{stew.id}/image", headers={"If-None-Match": etag})
    assert cached.status_code == 404
    assert client.get("/api/shared-with-me").json() == []
    assert client.post(f"/api/recipes/{stew.id}/copy").status_code == 404


def test_the_reader_removes_it_from_their_list(ana: User, ben: User, stew: Recipe) -> None:
    share(ana, stew, "ben@example.com")
    share(ana, stew, "cleo@example.com")
    client = signed_in_client(ben)

    assert client.delete(f"/api/shared-with-me/{stew.id}").status_code == 204

    assert client.get("/api/shared-with-me").json() == []
    assert statuses(client, stew) == (404, 404)
    sharing = signed_in_client(ana).get(f"/api/recipes/{stew.id}/sharing").json()
    assert [person["email"] for person in sharing["people"]] == ["cleo@example.com"]


def test_a_reader_cannot_change_or_share(ana: User, ben: User, stew: Recipe) -> None:
    [person] = share(ana, stew, "ben@example.com")["people"]
    link = turn_on_link(ana, stew)
    client = signed_in_client(ben)
    before = signed_in_client(ana).get(f"/api/recipes/{stew.address}").json()

    url = f"/api/recipes/{stew.id}"
    for response in (
        client.put(url, json=TOAST),
        client.delete(url),
        client.put(f"{url}/image", content=b"x"),
        client.delete(f"{url}/image"),
        client.get(f"{url}/sharing"),
        client.post(f"{url}/sharing/people", json={"email": "cleo@example.com"}),
        client.delete(f"{url}/sharing/people/{person['id']}"),
        client.post(f"{url}/sharing/link"),
        client.delete(f"{url}/sharing/link"),
    ):
        # A photo is checked before the recipe is looked up.
        assert response.status_code in (404, 422), response.request.url
        assert "ana@" not in response.text
    assert client.put(f"{url}/image", content=b"x").status_code == 422

    assert signed_in_client(ana).get(f"/api/recipes/{stew.address}").json() == before
    assert statuses(client, stew) == (200, 200)
    assert TestClient(app).get(link).status_code == 200
    assert count(RecipeShare) == 1


def test_sharing_needs_a_session(ana: User, stew: Recipe) -> None:
    nobody = TestClient(app)
    url = f"/api/recipes/{stew.id}"
    for response in (
        nobody.get(f"{url}/sharing"),
        nobody.post(f"{url}/sharing/people", json={"email": "ben@example.com"}),
        nobody.delete(f"{url}/sharing/people/{uuid.uuid4()}"),
        nobody.post(f"{url}/sharing/link"),
        nobody.delete(f"{url}/sharing/link"),
        nobody.post(f"{url}/copy"),
        nobody.get("/api/shared-with-me"),
        nobody.delete(f"/api/shared-with-me/{stew.id}"),
    ):
        assert response.status_code == 401
    assert (count(RecipeShare), count(RecipeLink)) == (0, 0)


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
    assert set(body) == set(own) - {"id", "address", "mine", "in_household", "photo_generation"}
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

    assert off.json() == {"people": [], "link": None}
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


def test_deleting_the_recipe_ends_all_sharing(ana: User, ben: User, stew: Recipe) -> None:
    share(ana, stew, "ben@example.com")
    link = turn_on_link(ana, stew)
    assert signed_in_client(ana).delete(f"/api/recipes/{stew.id}").status_code == 204
    assert TestClient(app).get(link).status_code == 404
    assert signed_in_client(ben).get("/api/shared-with-me").json() == []
    assert (count(RecipeShare), count(RecipeLink)) == (0, 0)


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
        log.info(line, "127.0.0.1:1", "GET", "/api/shared-with-me", "1.1", 200)
    assert "SECRET" not in caplog.text
    assert "/api/shared/[token]/image?v=1" in caplog.text
    assert "/api/shared-with-me" in caplog.text


# --- copies ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("way", ["person", "link"])
def test_a_copy_is_the_readers_own_and_stands_alone(
    ana: User, ben: User, stew: Recipe, way: str
) -> None:
    if way == "person":
        share(ana, stew, "ben@example.com")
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
