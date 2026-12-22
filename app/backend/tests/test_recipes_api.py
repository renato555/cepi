"""The recipes API: GET /api/recipes, /api/recipes/{address} and /api/recipes/{id}/image, for the
owner. `test_sharing` has the other readers."""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from helpers import make_lines, make_recipe, signed_in_client
from sqlalchemy import update

from cepi_api import db
from cepi_api.main import app
from cepi_api.models import Recipe, RecipeImage, User
from cepi_api.recipes import format_minutes

JPEG = b"\xff\xd8\xff\xe0" + b"fake jpeg body"
PNG = b"\x89PNG\r\n\x1a\n" + b"fake png body"


@pytest.mark.parametrize(
    ("minutes", "text"), [(0, "0 min"), (45, "45 min"), (60, "1 hr"), (75, "1 hr 15 min")]
)
def test_format_minutes(minutes: int, text: str) -> None:
    assert format_minutes(minutes) == text


# --- GET /api/recipes ---------------------------------------------------------------------------


def test_list_needs_a_session() -> None:
    assert TestClient(app).get("/api/recipes").status_code == 401


def test_list_is_empty_without_recipes(ana: User) -> None:
    response = signed_in_client(ana).get("/api/recipes")
    assert response.status_code == 200
    assert response.json() == []


def test_list_has_only_the_users_own_recipes_as_cards(ana: User, ben: User) -> None:
    pasta = make_recipe(ana, "tuna-pasta", photo=("image/jpeg", JPEG), meals=["lunch"])
    make_recipe(ana, "cold-salad", prep=5, cook=0)
    make_recipe(ben, "bens-secret-stew")

    cards = signed_in_client(ana).get("/api/recipes").json()

    assert [c["title"] for c in cards] == ["Cold Salad", "Tuna Pasta"]  # by title
    card = cards[1]
    assert card["id"] == str(pasta.id)
    assert card["address"] == f"tuna-pasta-{pasta.code}"
    assert card["description"] == "About tuna-pasta."
    assert card["servings"] == 2
    assert (card["prep_minutes"], card["cook_minutes"]) == (10, 65)
    assert card["prep_time"] == "10 min"
    assert card["cook_time"] == "1 hr 5 min"
    assert card["total_time"] == "1 hr 15 min"
    assert card["image_url"].startswith(f"/api/recipes/{pasta.id}/image?v=")
    assert cards[0]["image_url"] is None
    assert cards[0]["total_time"] == "5 min"
    assert (card["meals"], cards[0]["meals"]) == (["lunch"], [])
    assert set(card) == {
        "id",
        "address",
        "title",
        "description",
        "servings",
        "prep_minutes",
        "cook_minutes",
        "prep_time",
        "cook_time",
        "total_time",
        "image_url",
        "mine",
        "owner_name",
        "nutrition",
        "meals",
    }
    assert (card["mine"], card["owner_name"]) == (True, "ana")


def test_list_sorts_titles_case_insensitively(ana: User) -> None:
    make_recipe(ana, "b", title="banana bread")
    make_recipe(ana, "a", title="Apple Pie")
    make_recipe(ana, "c", title="Carrot Cake")
    titles = [c["title"] for c in signed_in_client(ana).get("/api/recipes").json()]
    assert titles == ["Apple Pie", "banana bread", "Carrot Cake"]


# --- GET /api/recipes/{id}/image ----------------------------------------------------------------


def test_image_for_its_owner_with_etag_and_private_caching(ana: User) -> None:
    recipe = make_recipe(ana, "tuna-pasta", photo=("image/png", PNG))
    client = signed_in_client(ana)
    url = client.get("/api/recipes").json()[0]["image_url"]

    response = client.get(url)

    assert response.status_code == 200
    assert response.content == PNG
    assert response.headers["content-type"] == "image/png"
    assert response.headers["cache-control"].startswith("private")
    etag = response.headers["etag"]
    assert etag.startswith('"') and etag.endswith('"')
    # The version in the URL is the ETag's, and the URL works without it too.
    assert url.endswith("?v=" + etag.strip('"'))
    assert client.get(f"/api/recipes/{recipe.id}/image").content == PNG


def test_image_with_matching_if_none_match_is_304(ana: User) -> None:
    recipe = make_recipe(ana, "tuna-pasta", photo=("image/jpeg", JPEG))
    client = signed_in_client(ana)
    url = f"/api/recipes/{recipe.id}/image"
    etag = client.get(url).headers["etag"]

    for header in (etag, f"W/{etag}", f'"other", {etag}', "*"):
        response = client.get(url, headers={"If-None-Match": header})
        assert response.status_code == 304, header
        assert response.content == b""
        assert response.headers["etag"] == etag
        assert response.headers["cache-control"].startswith("private")

    stale = client.get(url, headers={"If-None-Match": '"12345"'})
    assert stale.status_code == 200
    assert stale.content == JPEG


def test_new_photo_gets_a_new_etag_and_url(ana: User) -> None:
    recipe = make_recipe(ana, "tuna-pasta", photo=("image/jpeg", JPEG))
    client = signed_in_client(ana)
    url = f"/api/recipes/{recipe.id}/image"
    old_etag = client.get(url).headers["etag"]
    old_list_url = client.get("/api/recipes").json()[0]["image_url"]

    with db._session_factory()() as s:
        s.execute(
            update(RecipeImage)
            .where(RecipeImage.recipe_id == recipe.id)
            .values(data=PNG, content_type="image/png", updated_at=datetime(2030, 1, 1, tzinfo=UTC))
        )
        s.commit()

    response = client.get(url, headers={"If-None-Match": old_etag})
    assert response.status_code == 200
    assert response.content == PNG
    assert response.headers["etag"] != old_etag
    assert client.get("/api/recipes").json()[0]["image_url"] != old_list_url


def test_another_users_image_is_404(ana: User, ben: User) -> None:
    bens = make_recipe(ben, "bens-secret-stew", photo=("image/jpeg", JPEG))
    ben_client = signed_in_client(ben)
    etag = ben_client.get(f"/api/recipes/{bens.id}/image").headers["etag"]

    ana_client = signed_in_client(ana)
    response = ana_client.get(f"/api/recipes/{bens.id}/image")
    assert response.status_code == 404
    assert "etag" not in response.headers
    # Not even a 304 that would confirm the photo exists.
    assert (
        ana_client.get(f"/api/recipes/{bens.id}/image", headers={"If-None-Match": etag}).status_code
        == 404
    )


def test_image_404s(ana: User) -> None:
    no_photo = make_recipe(ana, "cold-salad")
    client = signed_in_client(ana)
    assert client.get(f"/api/recipes/{no_photo.id}/image").status_code == 404
    assert client.get(f"/api/recipes/{uuid.uuid4()}/image").status_code == 404
    assert client.get("/api/recipes/not-a-uuid/image").status_code == 404


def test_image_needs_a_session(ana: User) -> None:
    recipe = make_recipe(ana, "tuna-pasta", photo=("image/jpeg", JPEG))
    assert TestClient(app).get(f"/api/recipes/{recipe.id}/image").status_code == 401


# --- GET /api/recipes/{address} -----------------------------------------------------------------


def test_detail_needs_a_session(ana: User) -> None:
    recipe = make_recipe(ana, "tuna-pasta")
    assert TestClient(app).get(f"/api/recipes/{recipe.address}").status_code == 401


def test_detail_in_full_with_groups_and_notes(ana: User) -> None:
    ingredients = [
        {"item": "salt", "note": "to taste", "optional": False},
        {
            "group": "For the sauce",
            "items": [
                {
                    "item": "passata",
                    "amount": 400,
                    "amount_max": 500,
                    "unit": "ml",
                    "optional": False,
                },
                {
                    "item": "onion",
                    "amount": 0.5,
                    "unit": "piece",
                    "note": "in 2 cm pieces",
                    "optional": False,
                },
            ],
        },
        {"group": "To serve", "items": [{"item": "basil", "optional": True}]},
        {"item": "pepper", "optional": False},
    ]
    recipe = make_recipe(
        ana,
        "tuna-pasta",
        prep=10,
        cook=65,
        photo=("image/jpeg", JPEG),
        ingredients=ingredients,
        instructions=["Boil the pasta.", "Make the sauce.", "Toss together."],
        notes=["Use good tuna.", "Keeps for a day."],
        meals=["lunch", "dinner"],
    )
    client = signed_in_client(ana)

    response = client.get(f"/api/recipes/{recipe.address}")

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "id": str(recipe.id),
        "address": f"tuna-pasta-{recipe.code}",
        "mine": True,
        "owner_name": "ana",
        "title": "Tuna Pasta",
        "description": "About tuna-pasta.",
        "servings": 2,
        "prep_minutes": 10,
        "cook_minutes": 65,
        "prep_time": "10 min",
        "cook_time": "1 hr 5 min",
        "ingredients": ingredients,
        "instructions": ["Boil the pasta.", "Make the sauce.", "Toss together."],
        "notes": ["Use good tuna.", "Keeps for a day."],
        "image_url": body["image_url"],
        "meals": ["lunch", "dinner"],
        "nutrition": None,
        "photo_generation": None,
    }
    # The same versioned URL as the gallery card, and it serves the photo.
    assert body["image_url"] == client.get("/api/recipes").json()[0]["image_url"]
    assert client.get(body["image_url"]).content == JPEG


def test_detail_without_notes_or_photo_leaves_notes_out(ana: User) -> None:
    recipe = make_recipe(ana, "cold-salad", ingredients=[{"item": "cucumber"}, {"item": "salt"}])

    body = signed_in_client(ana).get(f"/api/recipes/{recipe.address}").json()

    assert "notes" not in body
    assert body["image_url"] is None
    # Fields a line doesn't have are left out.
    assert body["ingredients"] == [
        {"item": "cucumber", "optional": False},
        {"item": "salt", "optional": False},
    ]


def test_replacing_a_recipes_lines_keeps_the_new_order(ana: User) -> None:
    recipe = make_recipe(ana, "cold-salad", ingredients=[{"item": "old 1"}, {"item": "old 2"}])
    with db._session_factory()() as s:
        s.get_one(Recipe, recipe.id).ingredients = make_lines(
            [{"item": "c"}, {"item": "a"}, {"item": "b"}]
        )
        s.commit()

    body = signed_in_client(ana).get(f"/api/recipes/{recipe.address}").json()

    assert [line["item"] for line in body["ingredients"]] == ["c", "a", "b"]


def test_detail_of_a_missing_recipe_is_404(ana: User) -> None:
    make_recipe(ana, "tuna-pasta")
    client = signed_in_client(ana)
    for address in ("no-such-recipe", "tuna-pasta", "tuna-pasta-zzzzzz", "tuna-pasta-", "%00"):
        assert client.get(f"/api/recipes/{address}").status_code == 404, address


def test_only_the_code_in_an_address_counts(ana: User) -> None:
    recipe = make_recipe(ana, "tuna-pasta")
    client = signed_in_client(ana)
    for address in (recipe.code, f"old-name-{recipe.code}", f"Tuna-Pasta-{recipe.code.upper()}"):
        body = client.get(f"/api/recipes/{address}").json()
        assert (body["id"], body["address"]) == (str(recipe.id), recipe.address)


def test_detail_of_another_users_recipe_is_404(ana: User, ben: User) -> None:
    bens = make_recipe(ben, "bens-secret-stew", photo=("image/jpeg", JPEG))
    assert signed_in_client(ben).get(f"/api/recipes/{bens.address}").status_code == 200

    response = signed_in_client(ana).get(f"/api/recipes/{bens.address}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not found"}


def test_recipes_with_the_same_title_have_their_own_addresses(ana: User, ben: User) -> None:
    stews = [make_recipe(owner, "stew") for owner in (ana, ana, ben)]
    assert len({stew.address for stew in stews}) == 3
    client = signed_in_client(ana)
    for stew in stews[:2]:
        assert client.get(f"/api/recipes/{stew.address}").json()["id"] == str(stew.id)
