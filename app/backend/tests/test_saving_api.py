"""Writing recipes through the API: create, change, delete and photos, each only for the owner."""

import io
import uuid

import pytest
from fastapi.testclient import TestClient
from helpers import image_file, make_recipe, refusal, signed_in_client
from PIL import Image
from sqlalchemy import func, select

from cepi_api import db, saving
from cepi_api.addresses import slugify
from cepi_api.main import app
from cepi_api.models import Recipe, RecipeImage, RecipeIngredient, User
from cepi_api.photos import PhotosBusy
from cepi_api.saving import RecipeChange

STEW = {
    "language": "en",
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
    "language": "en",
    "title": "Toast",
    "servings": 1,
    "prep_minutes": 0,
    "cook_minutes": 0,
    "ingredients": [{"item": "bread"}],
    "instructions": ["Toast it."],
}


def count(model: type) -> int:
    with db._session_factory()() as s:
        return s.scalar(select(func.count()).select_from(model))


# --- create -------------------------------------------------------------------------------------


def test_a_created_recipe_reads_back_as_written(ana: User) -> None:
    client = signed_in_client(ana)

    response = client.post("/api/recipes", json=STEW)

    assert response.status_code == 201
    created = response.json()
    assert created["address"].startswith("bean-stew-")
    assert created["image_url"] is None
    assert {key: created[key] for key in STEW} == STEW
    assert client.get(f"/api/recipes/{created['address']}").json() == created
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
        ("language", "missing"),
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


# --- addresses----------------------------------------------------------------------------------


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


def test_a_taken_code_is_not_used_again(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    taken = make_recipe(ana, "toast").code
    codes = iter([taken, taken, "k3v9x2"])
    monkeypatch.setattr("cepi_api.saving.new_code", lambda: next(codes))
    created = signed_in_client(ana).post("/api/recipes", json=SMALLEST)
    assert created.json()["address"] == "toast-k3v9x2"


# --- change -------------------------------------------------------------------------------------


def test_an_update_replaces_the_content_and_keeps_the_code_and_photo(ana: User) -> None:
    client = signed_in_client(ana)
    old = client.post("/api/recipes", json=STEW).json()
    client.put(f"/api/recipes/{old['id']}/image", content=image_file())
    photo = client.get(f"/api/recipes/{old['address']}").json()["image_url"]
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
    assert (updated["id"], updated["image_url"]) == (old["id"], photo)
    # The readable part follows the title; the old address still works.
    code = old["address"].removeprefix("bean-stew-")
    assert updated["address"] == f"smoky-bean-stew-{code}"
    for address in (old["address"], updated["address"]):
        assert client.get(f"/api/recipes/{address}").json() == updated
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

    body = client.get(f"/api/recipes/{recipe.address}").json()
    assert body["ingredients"] == [{"item": "bread", "optional": False}]
    assert "notes" not in body
    with db._session_factory()() as s:
        after = s.get_one(Recipe, recipe.id)
        assert after.updated_at > after.created_at


def test_meals_are_kept_until_a_save_mentions_them(ana: User, ben: User) -> None:
    client = signed_in_client(ana)
    # Each once, in the order of a day.
    given = {"meals": ["snack", "breakfast", "snack"]}
    created = client.post("/api/recipes", json=STEW | given).json()
    assert created["meals"] == ["breakfast", "snack"]
    url = f"/api/recipes/{created['id']}"

    for silent in ({}, {"meals": None}):
        assert client.put(url, json=STEW | silent).json()["meals"] == ["breakfast", "snack"]
    assert client.put(url, json=STEW | {"meals": ["lunch"]}).json()["meals"] == ["lunch"]
    for wrong in (["brunch"], ["lunch", ""], "lunch", ["Lunch"]):
        assert client.put(url, json=STEW | {"meals": wrong}).status_code == 422
        assert client.post("/api/recipes", json=STEW | {"meals": wrong}).status_code == 422
    changed = signed_in_client(ben).put(url, json=STEW | {"meals": ["dinner"]})
    assert changed.status_code == 404
    assert [card["meals"] for card in client.get("/api/recipes").json()] == [["lunch"]]
    assert client.put(url, json=STEW | {"meals": []}).json()["meals"] == []
    assert client.post("/api/recipes", json=SMALLEST).json()["meals"] == []


def test_a_refused_update_changes_nothing(ana: User) -> None:
    client = signed_in_client(ana)
    old = client.post("/api/recipes", json=STEW).json()
    response = client.put(f"/api/recipes/{old['id']}", json={**STEW, "instructions": []})
    assert response.status_code == 422
    assert client.get(f"/api/recipes/{old['address']}").json() == old


# --- delete -------------------------------------------------------------------------------------


def test_delete_removes_the_recipe_its_lines_and_its_photo(ana: User) -> None:
    keep = make_recipe(ana, "keep", photo=("image/png", b"photo"))
    gone = make_recipe(ana, "gone", photo=("image/png", b"photo"))
    client = signed_in_client(ana)

    response = client.delete(f"/api/recipes/{gone.id}")

    assert (response.status_code, response.content) == (204, b"")
    assert client.get(f"/api/recipes/{gone.address}").status_code == 404
    assert [card["id"] for card in client.get("/api/recipes").json()] == [str(keep.id)]
    assert (count(RecipeIngredient), count(RecipeImage)) == (1, 1)
    assert client.delete(f"/api/recipes/{gone.id}").status_code == 404


# --- photos -------------------------------------------------------------------------------------


def test_a_photo_is_stored_replaced_and_removed(ana: User) -> None:
    recipe = make_recipe(ana, "stew")
    client = signed_in_client(ana)
    url = f"/api/recipes/{recipe.id}/image"

    assert client.put(url, content=image_file("PNG")).status_code == 204
    first = client.get(f"/api/recipes/{recipe.address}").json()["image_url"]
    response = client.get(first)
    assert response.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(response.content)).size == (40, 30)

    assert client.put(url, content=image_file("WEBP", "blue")).status_code == 204
    second = client.get(f"/api/recipes/{recipe.address}").json()["image_url"]
    assert second != first
    assert client.get(second).content != response.content

    assert client.delete(url).status_code == 204
    assert client.get(f"/api/recipes/{recipe.address}").json()["image_url"] is None
    assert client.delete(url).status_code == 204  # already gone is fine


def test_a_refused_photo_keeps_the_old_one(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    recipe = make_recipe(ana, "stew", photo=("image/png", b"photo"))
    client = signed_in_client(ana)
    url = f"/api/recipes/{recipe.id}/image"

    response = client.put(url, content=b"not an image")
    assert response.status_code == 422
    assert response.json() == refusal("photo_wrong_type")

    too_big = client.put(url, content=b"\xff" * (20 * 1024 * 1024 + 1))
    assert too_big.status_code == 422
    assert too_big.json() == refusal("photo_too_large", max_mb=20)
    assert client.get(url).content == b"photo"


def test_a_photo_sent_while_others_take_too_long_can_be_sent_again(
    ana: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    recipe = make_recipe(ana, "stew")
    client = signed_in_client(ana)
    url = f"/api/recipes/{recipe.id}/image"

    def busy(_upload) -> bytes:
        raise PhotosBusy("photos_busy", "Busy.")

    with monkeypatch.context() as patch:
        patch.setattr(saving, "prepare_photo", busy)
        response = client.put(url, content=image_file())
    assert (response.status_code, response.json()) == (
        503,
        {"detail": {"code": "photos_busy", "values": {}}},
    )
    assert client.put(url, content=image_file()).status_code == 204


# --- other users --------------------------------------------------------------------------------


def test_no_write_reaches_another_users_recipe(ana: User, ben: User) -> None:
    bens = make_recipe(ben, "stew", photo=("image/png", b"photo"))
    ben_client, ana_client = signed_in_client(ben), signed_in_client(ana)
    before = ben_client.get(f"/api/recipes/{bens.address}").json()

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

    assert ben_client.get(f"/api/recipes/{bens.address}").json() == before
    assert ben_client.get(before["image_url"]).content == b"photo"


# --- suggestions and guidance -------------------------------------------------------------------


def test_ingredient_items_are_the_users_own_once_each(ana: User, ben: User) -> None:
    make_recipe(ana, "a", ingredients=[{"item": "egg"}, {"item": "egg"}])
    make_recipe(ana, "b", ingredients=[{"item": "egg"}, {"group": "G", "items": [{"item": "bay"}]}])
    make_recipe(ben, "c", ingredients=[{"item": "secret spice"}])
    assert signed_in_client(ana).get("/api/ingredient-items").json() == ["bay", "egg"]


def test_every_field_says_how_to_write_it() -> None:
    schema = RecipeChange.model_json_schema()
    for part in (schema, schema["$defs"]["NewIngredientLine"], schema["$defs"]["Nutrition"]):
        assert all(field.get("description") for field in part["properties"].values())
