"""Writing recipes through the API: create, change, delete and photos, each only for the owner."""

import io
import uuid

import pytest
from fastapi.testclient import TestClient
from helpers import make_recipe, signed_in_client
from PIL import Image
from sqlalchemy import func, select

from cepi_api import db, saving
from cepi_api.main import app
from cepi_api.models import Recipe, RecipeImage, RecipeIngredient, User
from cepi_api.saving import RecipeContent, slugify

STEW = {
    "title": "Bean Stew",
    "description": "Thick and smoky.",
    "servings": 4,
    "prep_minutes": 15,
    "cook_minutes": 75,
    "ingredients": [
        {"item": "bean", "amount": 400, "amount_max": 500, "unit": "g", "optional": False},
        {
            "group": "For the base",
            "items": [
                {
                    "item": "onion",
                    "amount": 1.5,
                    "unit": "piece",
                    "note": "diced",
                    "optional": False,
                },
                {"item": "chilli", "note": "to taste", "optional": True},
            ],
        },
        {"item": "salt", "optional": False},
    ],
    "instructions": ["Fry the base.", "Simmer."],
    "notes": ["Better the next day."],
}
SMALLEST = {
    "title": "Toast",
    "servings": 1,
    "prep_minutes": 0,
    "cook_minutes": 0,
    "ingredients": [{"item": "bread"}],
    "instructions": ["Toast it."],
}


def image_file(format: str = "PNG", colour: str = "red") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), colour).save(out, format)
    return out.getvalue()


def count(model: type) -> int:
    with db._session_factory()() as s:
        return s.scalar(select(func.count()).select_from(model))


# --- create -------------------------------------------------------------------------------------


def test_a_created_recipe_reads_back_as_written(ana: User) -> None:
    client = signed_in_client(ana)

    response = client.post("/api/recipes", json=STEW)

    assert response.status_code == 201
    created = response.json()
    assert created["slug"] == "bean-stew"
    assert (created["prep_time"], created["cook_time"]) == ("15 min", "1 hr 15 min")
    assert created["image_url"] is None
    assert {key: created[key] for key in STEW} == STEW
    assert client.get("/api/recipes/bean-stew").json() == created
    assert [card["id"] for card in client.get("/api/recipes").json()] == [created["id"]]


def test_the_required_fields_are_enough(ana: User) -> None:
    created = signed_in_client(ana).post("/api/recipes", json=SMALLEST).json()
    assert created["description"] == ""
    assert "notes" not in created
    assert created["ingredients"] == [{"item": "bread", "optional": False}]


def test_every_problem_is_reported_with_its_place(ana: User) -> None:
    wrong = {
        "title": "  ",
        "servings": "",
        "prep_minutes": -5,
        "ingredients": [
            {"item": "rice", "amount": "a few", "unit": "g"},
            {"group": "", "items": [{"item": "egg", "amount": 2}]},
            {"group": "To serve", "items": []},
        ],
        "instructions": ["Cook.", " "],
        "notes": ["x" * 4001],
        "prep_time": "5 min",
    }

    response = signed_in_client(ana).post("/api/recipes", json=wrong)

    assert response.status_code == 422
    assert {(*e["loc"][1:], e["type"]) for e in response.json()["detail"]} == {
        ("title", "string_too_short"),
        ("servings", "int_type"),
        ("prep_minutes", "greater_than_equal"),
        ("cook_minutes", "missing"),
        ("ingredients", 0, "line", "amount", "float_type"),
        ("ingredients", 1, "group", "group", "string_too_short"),
        ("ingredients", 1, "group", "items", 0, "unit", "unit_missing"),
        ("ingredients", 2, "group", "items", "too_short"),
        ("instructions", 1, "string_too_short"),
        ("notes", 0, "string_too_long"),
        ("prep_time", "extra_forbidden"),
    }
    assert count(Recipe) == 0


def test_a_recipe_needs_an_ingredient_and_a_step_and_not_too_many(ana: User) -> None:
    client = signed_in_client(ana)

    def problems(**changes: object) -> list:
        response = client.post("/api/recipes", json={**SMALLEST, **changes})
        assert response.status_code == 422
        return [(e["loc"][1:], e["type"]) for e in response.json()["detail"]]

    assert problems(ingredients=[]) == [(["ingredients"], "too_short")]
    assert problems(instructions=[]) == [(["instructions"], "too_short")]
    big_group = {"group": "Half", "items": [{"item": "bread"}] * 101}
    assert problems(ingredients=[big_group, big_group]) == [([], "too_many_lines")]


def test_writing_needs_a_session(ana: User) -> None:
    recipe = make_recipe(ana, "stew", photo=("image/png", b"photo"))
    nobody = TestClient(app)
    assert nobody.post("/api/recipes", json=SMALLEST).status_code == 401
    assert nobody.put(f"/api/recipes/{recipe.id}", json=SMALLEST).status_code == 401
    assert nobody.delete(f"/api/recipes/{recipe.id}").status_code == 401
    assert nobody.put(f"/api/recipes/{recipe.id}/image", content=image_file()).status_code == 401
    assert nobody.delete(f"/api/recipes/{recipe.id}/image").status_code == 401
    assert nobody.get("/api/ingredient-items").status_code == 401
    assert (count(Recipe), count(RecipeImage)) == (1, 1)


# --- slugs --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("title", "slug"),
    [
        ("Spaghetti alla Carbonara", "spaghetti-alla-carbonara"),
        ("Čobanac, Đuveč & Žganci!", "cobanac-duvec-zganci"),
        ("ŠĆ", "sc"),
        ("Crème Brûlée 2.0", "creme-brulee-2-0"),
        ("Grandma's Pie", "grandmas-pie"),
        ("  ½ & ½  ", "1-2-1-2"),
        ("寿司", "recipe"),
        ("word " * 40, "-".join(["word"] * 20)),
        ("x" * 200, "x" * 100),
    ],
)
def test_slugify(title: str, slug: str) -> None:
    assert slugify(title) == slug


def test_a_taken_slug_gets_a_number(ana: User, ben: User) -> None:
    client = signed_in_client(ana)

    def slug_of(title: str) -> str:
        return client.post("/api/recipes", json={**SMALLEST, "title": title}).json()["slug"]

    assert [slug_of("Toast"), slug_of("Toast!"), slug_of("toast")] == [
        "toast",
        "toast-2",
        "toast-3",
    ]
    # Another user's slugs don't count.
    bens = signed_in_client(ben).post("/api/recipes", json=SMALLEST).json()
    assert bens["slug"] == "toast"


def test_a_slug_taken_at_the_same_moment_is_retried(
    ana: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_recipe(ana, "toast")
    real, calls = saving._free_slug, []

    def late(*args: object) -> str:
        calls.append(args)
        return "toast" if len(calls) == 1 else real(*args)

    monkeypatch.setattr(saving, "_free_slug", late)
    created = signed_in_client(ana).post("/api/recipes", json=SMALLEST)
    assert created.json()["slug"] == "toast-2"
    assert (count(Recipe), count(RecipeIngredient)) == (2, 2)


# --- change -------------------------------------------------------------------------------------


def test_an_update_replaces_the_content_and_keeps_slug_and_photo(ana: User) -> None:
    client = signed_in_client(ana)
    old = client.post("/api/recipes", json=STEW).json()
    client.put(f"/api/recipes/{old['id']}/image", content=image_file())
    photo = client.get("/api/recipes/bean-stew").json()["image_url"]
    base = STEW["ingredients"][1]
    changed = {
        **STEW,
        "title": "Smoky Bean Stew",
        "ingredients": [{**base, "items": base["items"][::-1]}, STEW["ingredients"][0]],
        "instructions": STEW["instructions"][::-1],
    }

    response = client.put(f"/api/recipes/{old['id']}", json=changed)

    assert response.status_code == 200
    updated = response.json()
    assert {key: updated[key] for key in changed} == changed
    assert (updated["id"], updated["slug"], updated["image_url"]) == (old["id"], "bean-stew", photo)
    assert client.get("/api/recipes/bean-stew").json() == updated
    assert count(RecipeIngredient) == 3


def test_an_update_clears_what_the_old_lines_had(ana: User) -> None:
    old_line = {
        "item": "egg",
        "amount": 2,
        "unit": "piece",
        "note": "large",
        "optional": True,
    }
    recipe = make_recipe(ana, "toast", ingredients=[old_line], notes=["Old note"])
    client = signed_in_client(ana)

    client.put(f"/api/recipes/{recipe.id}", json=SMALLEST)

    body = client.get("/api/recipes/toast").json()
    assert body["ingredients"] == [{"item": "bread", "optional": False}]
    assert "notes" not in body
    with db._session_factory()() as s:
        after = s.get_one(Recipe, recipe.id)
        assert after.updated_at > after.created_at


def test_a_refused_update_changes_nothing(ana: User) -> None:
    client = signed_in_client(ana)
    old = client.post("/api/recipes", json=STEW).json()
    response = client.put(f"/api/recipes/{old['id']}", json={**STEW, "instructions": []})
    assert response.status_code == 422
    assert client.get("/api/recipes/bean-stew").json() == old


# --- delete -------------------------------------------------------------------------------------


def test_delete_removes_the_recipe_its_lines_and_its_photo(ana: User) -> None:
    make_recipe(ana, "keep", photo=("image/png", b"photo"))
    gone = make_recipe(ana, "gone", photo=("image/png", b"photo"))
    client = signed_in_client(ana)

    response = client.delete(f"/api/recipes/{gone.id}")

    assert (response.status_code, response.content) == (204, b"")
    assert client.get("/api/recipes/gone").status_code == 404
    assert [card["slug"] for card in client.get("/api/recipes").json()] == ["keep"]
    assert (count(RecipeIngredient), count(RecipeImage)) == (1, 1)
    assert client.delete(f"/api/recipes/{gone.id}").status_code == 404


# --- photos -------------------------------------------------------------------------------------


def test_a_photo_is_stored_replaced_and_removed(ana: User) -> None:
    recipe = make_recipe(ana, "stew")
    client = signed_in_client(ana)
    url = f"/api/recipes/{recipe.id}/image"

    assert client.put(url, content=image_file("PNG")).status_code == 204
    first = client.get("/api/recipes/stew").json()["image_url"]
    response = client.get(first)
    assert response.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(response.content)).size == (40, 30)

    assert client.put(url, content=image_file("WEBP", "blue")).status_code == 204
    second = client.get("/api/recipes/stew").json()["image_url"]
    assert second != first
    assert client.get(second).content != response.content

    assert client.delete(url).status_code == 204
    assert client.get("/api/recipes/stew").json()["image_url"] is None
    assert client.delete(url).status_code == 204  # already gone is fine


def test_a_refused_photo_keeps_the_old_one(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    recipe = make_recipe(ana, "stew", photo=("image/png", b"photo"))
    client = signed_in_client(ana)
    url = f"/api/recipes/{recipe.id}/image"

    response = client.put(url, content=b"not an image")
    assert response.status_code == 422
    assert response.json() == {"detail": "This file isn't a JPEG, PNG or WebP image."}

    too_big = client.put(url, content=b"\xff" * (20 * 1024 * 1024 + 1))
    assert too_big.status_code == 422
    assert "20 MB" in too_big.json()["detail"]
    assert client.get(url).content == b"photo"


# --- other users --------------------------------------------------------------------------------


def test_no_write_reaches_another_users_recipe(ana: User, ben: User) -> None:
    bens = make_recipe(ben, "stew", photo=("image/png", b"photo"))
    ben_client, ana_client = signed_in_client(ben), signed_in_client(ana)
    before = ben_client.get("/api/recipes/stew").json()

    for recipe_id in (bens.id, uuid.uuid4(), "not-an-id"):
        url = f"/api/recipes/{recipe_id}"
        for response in (
            ana_client.put(url, json=SMALLEST),
            ana_client.delete(url),
            ana_client.put(f"{url}/image", content=image_file()),
            ana_client.delete(f"{url}/image"),
        ):
            # The same answer whether it is someone else's or doesn't exist.
            assert (response.status_code, response.json()) == (404, {"detail": "Not found"})

    assert ben_client.get("/api/recipes/stew").json() == before
    assert ben_client.get(before["image_url"]).content == b"photo"


# --- suggestions and guidance -------------------------------------------------------------------


def test_ingredient_items_are_the_users_own_once_each(ana: User, ben: User) -> None:
    make_recipe(ana, "a", ingredients=[{"item": "egg"}, {"item": "egg"}])
    make_recipe(ana, "b", ingredients=[{"item": "egg"}, {"group": "G", "items": [{"item": "bay"}]}])
    make_recipe(ben, "c", ingredients=[{"item": "secret spice"}])
    assert signed_in_client(ana).get("/api/ingredient-items").json() == ["bay", "egg"]


def test_every_field_says_how_to_write_it() -> None:
    schema = RecipeContent.model_json_schema()
    for part in (schema, schema["$defs"]["NewIngredientLine"]):
        assert all(field.get("description") for field in part["properties"].values())
