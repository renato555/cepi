"""The recipes API: GET /api/recipes, /api/recipes/{slug} and /api/recipes/{id}/image, scoped to
their owner."""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from cepi_api import auth, db
from cepi_api.main import app
from cepi_api.models import Recipe, RecipeImage, User

JPEG = b"\xff\xd8\xff\xe0" + b"fake jpeg body"
PNG = b"\x89PNG\r\n\x1a\n" + b"fake png body"


def make_user(email: str) -> User:
    with db._session_factory()() as s:
        user = User(google_sub=f"sub-{email}", email=email, name=email.split("@")[0])
        s.add(user)
        s.commit()
        return user


def make_recipe(
    owner: User,
    slug: str,
    *,
    title: str | None = None,
    prep: int = 10,
    cook: int = 65,
    photo: tuple[str, bytes] | None = None,
    ingredients: list | None = None,
    instructions: list[str] | None = None,
    notes: list[str] | None = None,
) -> Recipe:
    with db._session_factory()() as s:
        recipe = Recipe(
            owner_id=owner.id,
            slug=slug,
            title=title or slug.replace("-", " ").title(),
            description=f"About {slug}.",
            servings="2–4",
            prep_minutes=prep,
            cook_minutes=cook,
            ingredients=ingredients or [{"group": "Base", "items": ["200g pasta"]}],
            instructions=instructions or ["Cook it."],
            notes=notes or [],
        )
        if photo:
            recipe.image = RecipeImage(content_type=photo[0], data=photo[1])
        s.add(recipe)
        s.commit()
        return recipe


def signed_in_client(user: User) -> TestClient:
    with db._session_factory()() as s:
        token = auth.start_session(s, s.merge(user))
        s.commit()
    client = TestClient(app)
    client.cookies.set(auth.SESSION_COOKIE, token)
    return client


@pytest.fixture
def ana() -> User:
    return make_user("ana@example.com")


@pytest.fixture
def ben() -> User:
    return make_user("ben@example.com")


# --- GET /api/recipes ---------------------------------------------------------------------------


def test_list_needs_a_session() -> None:
    assert TestClient(app).get("/api/recipes").status_code == 401


def test_list_is_empty_without_recipes(ana: User) -> None:
    response = signed_in_client(ana).get("/api/recipes")
    assert response.status_code == 200
    assert response.json() == []


def test_list_has_only_the_users_own_recipes_as_cards(ana: User, ben: User) -> None:
    pasta = make_recipe(ana, "tuna-pasta", prep=10, cook=65, photo=("image/jpeg", JPEG))
    make_recipe(ana, "cold-salad", prep=5, cook=0)
    make_recipe(ben, "bens-secret-stew")

    cards = signed_in_client(ana).get("/api/recipes").json()

    assert [c["slug"] for c in cards] == ["cold-salad", "tuna-pasta"]  # by title
    card = cards[1]
    assert card["id"] == str(pasta.id)
    assert card["title"] == "Tuna Pasta"
    assert card["description"] == "About tuna-pasta."
    assert card["servings"] == "2–4"
    assert card["prep_time"] == "10 min"
    assert card["cook_time"] == "1 hr 5 min"
    assert card["total_time"] == "1 hr 15 min"
    assert card["image_url"].startswith(f"/api/recipes/{pasta.id}/image?v=")
    assert cards[0]["image_url"] is None
    assert cards[0]["total_time"] == "5 min"
    assert set(card) == {
        "id",
        "slug",
        "title",
        "description",
        "servings",
        "prep_time",
        "cook_time",
        "total_time",
        "image_url",
    }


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


# --- GET /api/recipes/{slug} --------------------------------------------------------------------


def test_detail_needs_a_session(ana: User) -> None:
    make_recipe(ana, "tuna-pasta")
    assert TestClient(app).get("/api/recipes/tuna-pasta").status_code == 401


def test_detail_in_the_schemas_shape_with_groups_and_notes(ana: User) -> None:
    ingredients = [
        "Salt to taste",
        {"group": "For the sauce", "items": ["400ml passata", "2 cloves garlic"]},
        {"group": "To serve", "items": ["Basil"]},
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
    )
    client = signed_in_client(ana)

    response = client.get("/api/recipes/tuna-pasta")

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "id": str(recipe.id),
        "slug": "tuna-pasta",
        "title": "Tuna Pasta",
        "description": "About tuna-pasta.",
        "servings": "2–4",
        "prep_time": "10 min",
        "cook_time": "1 hr 5 min",
        "ingredients": ingredients,
        "instructions": ["Boil the pasta.", "Make the sauce.", "Toss together."],
        "notes": ["Use good tuna.", "Keeps for a day."],
        "image_url": body["image_url"],
    }
    # The same versioned URL as the gallery card, and it serves the photo.
    assert body["image_url"] == client.get("/api/recipes").json()[0]["image_url"]
    assert client.get(body["image_url"]).content == JPEG


def test_detail_without_notes_or_photo_leaves_notes_out(ana: User) -> None:
    make_recipe(ana, "cold-salad", ingredients=["1 cucumber", "Salt"])

    body = signed_in_client(ana).get("/api/recipes/cold-salad").json()

    assert "notes" not in body
    assert body["image_url"] is None
    assert body["ingredients"] == ["1 cucumber", "Salt"]


def test_detail_of_a_missing_recipe_is_404(ana: User) -> None:
    make_recipe(ana, "tuna-pasta")
    client = signed_in_client(ana)
    assert client.get("/api/recipes/no-such-recipe").status_code == 404
    assert client.get("/api/recipes/Tuna-Pasta").status_code == 404


def test_detail_of_another_users_recipe_is_404(ana: User, ben: User) -> None:
    make_recipe(ben, "bens-secret-stew", photo=("image/jpeg", JPEG))
    assert signed_in_client(ben).get("/api/recipes/bens-secret-stew").status_code == 200

    response = signed_in_client(ana).get("/api/recipes/bens-secret-stew")

    assert response.status_code == 404
    assert response.json() == {"detail": "Not found"}


def test_detail_with_the_same_slug_for_two_users_gives_each_their_own(ana: User, ben: User) -> None:
    mine = make_recipe(ana, "stew", title="Ana's Stew")
    make_recipe(ben, "stew", title="Ben's Stew")

    body = signed_in_client(ana).get("/api/recipes/stew").json()

    assert body["id"] == str(mine.id)
    assert body["title"] == "Ana's Stew"
