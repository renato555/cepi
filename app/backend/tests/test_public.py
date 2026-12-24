"""CEPI's public recipes: what everyone gets, and the command that writes them."""

import copy
import io
import json
import sys

import pytest
from fastapi.testclient import TestClient
from helpers import FakeImageModel, image_file, make_recipe, signed_in_client
from pydantic import ValidationError
from sqlalchemy import select, text

from cepi_api import collection, db, gemini, saving
from cepi_api.collection import PublicDish
from cepi_api.main import app
from cepi_api.models import Recipe, RecipeImage, User


def dish(key: str = "bean-stew", en: str = "Bean Stew", hr: str = "Varivo od graha") -> dict:
    def version(language: str, title: str, item: str, heading: str) -> dict:
        return {
            "language": language,
            "title": title,
            "servings": 4,
            "prep_minutes": 10,
            "cook_minutes": 40,
            "ingredients": [
                {"item": item, "amount": 400, "unit": "g"},
                {"group": heading, "items": [{"item": "sol" if language == "hr" else "salt"}]},
            ],
            "instructions": ["Cook it."],
            "notes": ["Keeps for three days."],
            "meals": ["lunch", "dinner"],
            "nutrition": {"calories": 300, "protein": 20, "carbs": 40, "fat": 6},
        }

    return {
        "key": key,
        "en": version("en", en, "bean", "To serve"),
        "hr": version("hr", hr, "grah", "Za posluživanje"),
    }


def publish(*dishes: dict) -> dict[str, int]:
    with db.new_session() as s:
        return dict(collection.import_dishes(s, [PublicDish.model_validate(d) for d in dishes]))


def in_croatian(user: User) -> TestClient:
    client = signed_in_client(user)
    assert client.put("/api/me/language", json={"language": "hr"}).status_code == 200
    return client


def listed(client: TestClient) -> list[str]:
    response = client.get("/api/public")
    assert response.status_code == 200, response.text
    return [card["title"] for card in response.json()]


def test_everyone_gets_each_dish_once_in_their_language(ana: User, ben: User) -> None:
    publish(dish())
    english, croatian = signed_in_client(ana), in_croatian(ben)
    assert (listed(english), listed(croatian)) == (["Bean Stew"], ["Varivo od graha"])

    [card] = english.get("/api/public").json()
    assert (card["language"], card["meals"]) == ("en", ["lunch", "dinner"])
    assert not {"id", "mine", "owner_name"} & card.keys()

    # The English version's address leads to theirs, and so does the copy.
    recipe = croatian.get(f"/api/public/{card['address']}").json()
    assert (recipe["title"], recipe["ingredients"][0]["item"]) == ("Varivo od graha", "grah")
    copied = croatian.post(f"/api/public/{card['address']}/copy")
    assert copied.status_code == 201
    assert (copied.json()["title"], copied.json()["mine"]) == ("Varivo od graha", True)
    assert copied.json()["address"] not in (card["address"], recipe["address"])
    assert listed(croatian) == ["Varivo od graha"]


def test_the_photo_is_there_in_the_readers_language(ana: User) -> None:
    publish(dish())
    with db.new_session() as s:
        for recipe in s.scalars(select(Recipe)):
            recipe.image = RecipeImage(content_type="image/jpeg", data=recipe.language.encode())
        s.commit()
    client = signed_in_client(ana)
    [card] = client.get("/api/public").json()
    assert client.get(card["image_url"]).content == b"en"


def test_a_visitor_gets_no_public_recipe(ana: User) -> None:
    publish(dish())
    [card] = signed_in_client(ana).get("/api/public").json()
    visitor = TestClient(app)
    # One that isn't there answers the same.
    for path in ("", f"/{card['address']}", f"/{card['address']}/image", "/gone-k3v9x2"):
        response = visitor.get(f"/api/public{path}")
        assert response.status_code == 401
        assert "Stew" not in response.text
    assert visitor.post(f"/api/public/{card['address']}/copy").status_code == 401


def test_peoples_recipes_and_public_ones_stay_apart(ana: User) -> None:
    publish(dish())
    own = make_recipe(ana, "toast")
    client = signed_in_client(ana)
    [card] = client.get("/api/public").json()
    assert card["title"] == "Bean Stew"
    for path in ("", "/image"):
        assert client.get(f"/api/public/{own.address}{path}").status_code == 404
    assert client.post(f"/api/public/{own.address}/copy").status_code == 404

    assert [each["title"] for each in client.get("/api/recipes").json()] == ["Toast"]
    assert client.get("/api/ingredient-items").json() == ["pasta"]
    assert client.get(f"/api/recipes/{card['address']}").status_code == 404
    with db.new_session() as s:
        public = s.scalar(select(Recipe.id).where(Recipe.language == "en", Recipe.dish_key != ""))
    assert client.delete(f"/api/recipes/{public}").status_code == 404
    assert client.get(f"/api/recipes/{public}/sharing").status_code == 404


def test_importing_again_changes_only_what_is_different(ana: User) -> None:
    assert publish(dish(), dish("toast", "Toast", "Tost")) == {"added": 2}
    client = signed_in_client(ana)
    before = {card["title"]: card["address"] for card in client.get("/api/public").json()}
    assert publish(dish(), dish("toast", "Toast", "Tost")) == {"unchanged": 2}

    better = dish(en="Smoky Bean Stew")
    for language in ("en", "hr"):
        better[language]["ingredients"][0]["amount"] = 500
    assert publish(better) == {"changed": 1}
    after = {card["title"]: card["address"] for card in client.get("/api/public").json()}
    assert after.keys() == {"Smoky Bean Stew", "Toast"}
    # The code stays, so the old address works.
    old = client.get(f"/api/public/{before['Bean Stew']}").json()
    assert (old["title"], old["ingredients"][0]["amount"]) == ("Smoky Bean Stew", 500)
    assert old["nutrition"]["outdated"] is False


def test_an_import_is_all_or_nothing(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    save = saving.save_public_dish

    def fails_at_the_second(s, key, versions) -> None:
        if key == "toast":
            raise RuntimeError
        save(s, key, versions)

    monkeypatch.setattr(saving, "save_public_dish", fails_at_the_second)
    with pytest.raises(RuntimeError):
        publish(dish(), dish("toast", "Toast", "Tost"))
    assert listed(signed_in_client(ana)) == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda hr: hr.update(servings=2), "differ in servings"),
        (lambda hr: hr.update(cook_minutes=45), "differ in times"),
        (lambda hr: hr.update(meals=["lunch"]), "differ in meals"),
        (lambda hr: hr["nutrition"].update(fat=7), "differ in nutrition"),
        (lambda hr: hr["ingredients"][0].update(amount=300), "differ in amounts"),
        (lambda hr: hr["ingredients"].reverse(), "ingredient groups"),
        (lambda hr: hr["instructions"].append("Jedi."), "number of steps"),
        (lambda hr: hr.update(notes=[]), "number of notes"),
        (lambda hr: hr.update(language="en"), "another language"),
        (lambda hr: hr.update(nutrition=None), "are missing"),
    ],
)
def test_versions_that_do_not_say_the_same_are_refused(change, message: str) -> None:
    wrong = copy.deepcopy(dish())
    change(wrong["hr"])
    with pytest.raises(ValidationError, match=message):
        PublicDish.model_validate(wrong)


def run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture, *args: str, given: str = ""
) -> str:
    monkeypatch.setattr(sys, "argv", ["collection", *args])
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(given.encode())))
    collection.main()
    return capsys.readouterr().out


def test_the_command_imports_exports_and_removes(
    ana: User, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    given = json.dumps([dish(), dish("toast", "Toast", "Tost")])
    assert run(monkeypatch, capsys, "check", given=given) == "2 dishes are fine.\n"
    client = signed_in_client(ana)
    assert listed(client) == []

    assert run(monkeypatch, capsys, "import", given=given) == "2 added\n"
    exported = run(monkeypatch, capsys, "export")
    assert [each["key"] for each in json.loads(exported)] == ["bean-stew", "toast"]
    assert run(monkeypatch, capsys, "import", given=exported) == "2 unchanged\n"

    [address] = [c["address"] for c in client.get("/api/public").json() if c["title"] == "Toast"]
    copied = client.post(f"/api/public/{address}/copy").json()
    with pytest.raises(SystemExit, match="gone"):
        run(monkeypatch, capsys, "remove", "toast", "gone")
    assert len(listed(client)) == 2
    assert run(monkeypatch, capsys, "remove", "toast") == "1 removed\n"
    assert listed(client) == ["Bean Stew"]
    assert client.get(f"/api/public/{address}").status_code == 404
    assert client.get(f"/api/recipes/{copied['address']}").status_code == 200


def test_the_command_refuses_the_same_dish_twice_and_says_where_a_mistake_is(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    with pytest.raises(SystemExit, match="More than once: bean-stew"):
        run(monkeypatch, capsys, "import", given=json.dumps([dish(), dish()]))
    wrong = dish()
    wrong["hr"]["servings"] = 0
    with pytest.raises(SystemExit, match="Nothing was changed"):
        run(monkeypatch, capsys, "import", given=json.dumps([wrong]))
    assert "0.hr.servings" in capsys.readouterr().err


def test_every_recipe_is_a_persons_or_a_public_dish(ana: User) -> None:
    recipe = make_recipe(ana, "toast")
    publish(dish())
    for change in ("owner_id = NULL", "dish_key = 'bean-stew'"):
        with pytest.raises(Exception, match="ck_recipes_owner_or_dish"):
            with db.get_engine().begin() as c:
                c.execute(text(f"UPDATE recipes SET {change} WHERE id = '{recipe.id}'"))


def photo_of(client: TestClient, title: str) -> bytes | None:
    [url] = [c["image_url"] for c in client.get("/api/public").json() if c["title"] == title]
    return url and client.get(url).content


def test_a_dish_gets_one_generated_photo_for_both_languages(
    ana: User,
    ben: User,
    image_model: FakeImageModel,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    publish(dish(), dish("toast", "Toast", "Tost"))
    out = run(monkeypatch, capsys, "generate-photos", "bean-stew")
    assert out == "bean-stew: made\n"
    [request] = image_model.requests
    assert "Bean Stew" in request and "Varivo" not in request
    english, croatian = signed_in_client(ana), in_croatian(ben)
    photo = photo_of(english, "Bean Stew")
    assert photo and photo == photo_of(croatian, "Varivo od graha")
    assert photo_of(english, "Toast") is None

    # It is paid for once, unless someone asks for another.
    assert "has a photo" in run(monkeypatch, capsys, "generate-photos", "bean-stew")
    with pytest.raises(SystemExit, match="Not there: gone"):
        run(monkeypatch, capsys, "generate-photos", "toast", "gone")
    assert len(image_model.requests) == 1
    image_model.answer = image_file("JPEG", "red")
    run(monkeypatch, capsys, "generate-photos", "--again", "bean-stew")
    red = photo_of(english, "Bean Stew")
    assert red != photo

    # A correction keeps the photo, and another CEPI can have it.
    publish(dish(en="Smoky Bean Stew"))
    assert photo_of(english, "Smoky Bean Stew") == red
    exported = run(monkeypatch, capsys, "export-photos")
    assert run(monkeypatch, capsys, "import-photos", given=exported) == "1 unchanged\n"
    with db.get_engine().begin() as c:
        c.execute(text("DELETE FROM recipe_images"))
    assert run(monkeypatch, capsys, "import-photos", given=exported) == "1 added\n"
    assert photo_of(croatian, "Varivo od graha") == red


def test_a_photo_that_fails_does_not_stop_the_others(
    ana: User,
    image_model: FakeImageModel,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    publish(dish(), dish("toast", "Toast", "Tost"))
    make = image_model.make_image

    def refuses_toast(request: str) -> bytes:
        if "Toast" in request:
            raise gemini.ImageRefused("refused: safety")
        return make(request)

    monkeypatch.setattr(image_model, "make_image", refuses_toast)
    with pytest.raises(SystemExit, match="weren't made"):
        run(monkeypatch, capsys, "generate-photos", "bean-stew", "toast")
    assert "toast: failed: refused: safety" in capsys.readouterr().out
    client = signed_in_client(ana)
    assert photo_of(client, "Bean Stew") and photo_of(client, "Toast") is None
