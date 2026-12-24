"""The MCP's tools, called over HTTP with a connected app's token."""

import base64
import io
import json
import logging
import re
import uuid
from datetime import UTC, datetime
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from helpers import (
    FakeImageModel,
    call_mcp,
    connect,
    dish,
    image_file,
    live_together,
    make_recipe,
    move_out,
    publish,
    signed_in_client,
)
from PIL import Image
from sqlalchemy import func, select

from cepi_api import db, mcp_server
from cepi_api.gemini import ImageRefused
from cepi_api.models import PhotoGeneration, Recipe, RecipeImage, User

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
                }
            ],
        },
        {"item": "salt", "note": "to taste", "optional": True},
    ],
    "instructions": ["Fry the base.", "Simmer."],
    "notes": ["Better the next day."],
}


# The page of the groceries, which every answer about them names.
GROCERIES = "http://localhost/groceries"


class Claude:
    """Calls tools as one person's connected Claude."""

    def __init__(self, web: TestClient, user: User) -> None:
        self.web = web
        self.token = connect(web, user)["access_token"]

    def _call(self, tool: str, arguments: dict) -> tuple[bool, str]:
        params = {"name": tool, "arguments": arguments}
        response = call_mcp(self.web, self.token, "tools/call", params)
        assert response.status_code == 200, response.text
        result = response.json()["result"]
        [content] = result["content"]
        assert "structuredContent" not in result
        return result.get("isError", False), content["text"]

    def __call__(self, tool: str, **arguments) -> dict:
        failed, text = self._call(tool, arguments)
        assert not failed, text
        return json.loads(text)

    def fails(self, tool: str, **arguments) -> str:
        failed, text = self._call(tool, arguments)
        assert failed, text
        return text


@pytest.fixture
def claude(web: TestClient, ana: User) -> Claude:
    return Claude(web, ana)


@pytest.fixture
def photo_claude(image_model: FakeImageModel, web: TestClient, ana: User) -> Claude:
    """Claude at a CEPI that can generate photos."""
    return Claude(web, ana)


def initialize(web: TestClient, claude: Claude) -> dict:
    params = {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "1"},
    }
    return call_mcp(web, claude.token, "initialize", params).json()["result"]


def tools_of(web: TestClient, claude: Claude) -> dict[str, dict]:
    result = call_mcp(web, claude.token, "tools/list").json()["result"]
    return {tool["name"]: tool for tool in result["tools"]}


def titles(found: dict) -> list[str]:
    return [recipe["title"] for recipe in found["recipes"]]


# --- the server -----------------------------------------------------------------------------------


def test_the_server_introduces_itself(web: TestClient, claude: Claude) -> None:
    result = initialize(web, claude)
    assert result["serverInfo"]["name"] == "cepi"
    assert result["instructions"] == mcp_server.instructions(photos=False)
    assert "Photos can't be generated here" in result["instructions"]
    for photos in (True, False):
        assert len(mcp_server.instructions(photos=photos)) < 4096  # Claude Code cuts off the rest


def test_these_are_all_the_tools_and_none_deletes_or_shares_a_recipe(
    web: TestClient, claude: Claude
) -> None:
    tools = tools_of(web, claude)
    assert set(tools) == {
        "get_overview",
        "search_recipes",
        "get_recipe",
        "show_recipes",
        "show_checklist",
        "save_checklist",
        "create_recipe",
        "save_copy",
        "update_recipe",
        "update_preferences",
        "update_groceries",
    }  # and generate_photo, with a key
    read_only = {name for name, tool in tools.items() if tool["annotations"]["readOnlyHint"]}
    assert read_only == {
        "get_overview",
        "search_recipes",
        "get_recipe",
        "show_recipes",
        "show_checklist",
    }

    # How to write a recipe comes from the one definition of it.
    content = tools["create_recipe"]["inputSchema"]["$defs"]
    assert "title case" in content["RecipeContent"]["properties"]["title"]["description"]
    assert "lowercase singular" in content["NewIngredientLine"]["properties"]["item"]["description"]
    item = tools["update_groceries"]["inputSchema"]["$defs"]["ToBuy"]["properties"]
    assert "lowercase singular" in item["name"]["description"]


def test_claude_is_told_what_to_remember(web: TestClient, claude: Claude) -> None:
    told = initialize(web, claude)["instructions"]
    tool = " ".join(tools_of(web, claude)["update_preferences"]["description"].split())
    assert "offer to remember it" in told and "after a yes" in told
    assert "follow them over the advice here" in told
    assert "nothing private there" in told
    assert "said yes to your offer" in tool and "private things don't belong" in tool


def test_claude_is_told_how_to_suggest_meals_and_buy_for_them(
    web: TestClient, claude: Claude
) -> None:
    told = initialize(web, claude)["instructions"]
    steps = ("call get_overview", "ask in one go", "Propose them", "ingredients on the groceries")
    places = [told.index(step) for step in steps]
    assert places == sorted(places)
    assert "the same ingredients in several" in told and "call show_checklist" in told


# --- recipes --------------------------------------------------------------------------------------


def test_a_created_recipe_is_the_one_the_app_shows(ana: User, claude: Claude) -> None:
    saved = claude("create_recipe", recipe=STEW)
    assert saved["title"] == "Bean Stew"
    assert saved["version"] == 1
    assert saved["url"].startswith("http://localhost/recipes/bean-stew-")

    # The link's path is the API's, with /api in front.
    shown = signed_in_client(ana).get("/api" + urlsplit(saved["url"]).path).json()
    assert shown["id"] == saved["id"]
    assert {field: shown[field] for field in STEW} == STEW

    read = claude("get_recipe", id=saved["id"])
    assert read == {
        "id": saved["id"],
        "version": 1,
        "url": saved["url"],
        "photo": "none",
        "recipe": STEW,
    }


def test_a_recipe_can_arrive_as_json_text(claude: Claude) -> None:
    """Some Claude apps send nested values like that."""
    assert claude("create_recipe", recipe=json.dumps(STEW))["title"] == "Bean Stew"


def test_the_check_is_the_apis_and_names_the_field(claude: Claude, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    wrong = STEW | {"servings": 0, "ingredients": [{"item": "Secret Truffle", "amount": 1}]}
    message = claude.fails("create_recipe", recipe=wrong)
    assert "recipe.servings" in message
    assert "recipe.ingredients.0.line.item\n  The item must be lowercase" in message
    assert "things you count are 'piece'" in message
    assert "Truffle" not in caplog.text
    with db.new_session() as s:
        assert s.scalar(select(func.count()).select_from(Recipe)) == 0


def test_a_recipe_too_long_for_claude_to_read_is_refused(claude: Claude) -> None:
    message = claude.fails("create_recipe", recipe=STEW | {"notes": ["x" * 4000] * 13})
    assert "at most 50000 characters altogether" in message


def test_search_finds_words_in_title_description_and_ingredients(ana, claude: Claude) -> None:
    salad = make_recipe(ana, "tuna-salad", ingredients=[{"item": "canned tuna"}, {"item": "bean"}])
    make_recipe(ana, "bean-stew", ingredients=[{"item": "bean"}, {"item": "onion"}])
    make_recipe(ana, "pasta", title="100% Pasta")

    assert titles(claude("search_recipes")) == ["100% Pasta", "Bean Stew", "Tuna Salad"]
    assert titles(claude("search_recipes", query="TUNA")) == ["Tuna Salad"]
    assert titles(claude("search_recipes", query="bean")) == ["Bean Stew", "Tuna Salad"]
    assert titles(claude("search_recipes", query="onion  stew")) == ["Bean Stew"]
    assert titles(claude("search_recipes", query="about pasta")) == ["100% Pasta"]
    assert titles(claude("search_recipes", query="%")) == ["100% Pasta"]
    assert titles(claude("search_recipes", query="_")) == []
    assert titles(claude("search_recipes", query="onion\x00")) == ["Bean Stew"]
    assert titles(claude("search_recipes", query="onion tuna")) == []

    [entry] = claude("search_recipes", query="canned")["recipes"]
    assert entry["items"] == ["canned tuna", "bean"]
    assert entry["total_minutes"] == 75
    assert entry["url"] == f"http://localhost/recipes/{salad.address}"
    assert set(entry) == {
        "id",
        "title",
        "language",
        "description",
        "servings",
        "total_minutes",
        "items",
        "url",
    }


def test_search_limits_the_total_time(ana: User, claude: Claude) -> None:
    make_recipe(ana, "quick", prep=10, cook=20)
    make_recipe(ana, "slow", prep=10, cook=21)
    assert titles(claude("search_recipes", max_total_minutes=30)) == ["Quick"]


def test_search_by_meal_calories_and_protein(ana: User, claude: Claude) -> None:
    def values(calories: float, protein: float) -> dict[str, float]:
        return {"calories": calories, "protein": protein, "carbs": 10, "fat": 5}

    make_recipe(ana, "oats", prep=5, cook=5, meals=["breakfast"], nutrition=values(450, 12))
    omelette = {"meals": ["breakfast", "dinner"], "nutrition": values(450.1, 30)}
    make_recipe(ana, "omelette", prep=5, cook=10, **omelette)
    make_recipe(ana, "stew", meals=["dinner"], nutrition=values(700, 29.9))
    make_recipe(ana, "unknown")

    def found(**arguments) -> list[str]:
        return titles(claude("search_recipes", **arguments))

    assert found(meal="breakfast") == ["Oats", "Omelette"]
    assert found(meal="snack") == []
    assert found(max_calories=450) == ["Oats"]
    assert found(min_protein=30) == ["Omelette"]
    assert found(max_calories=0) == []
    # A limit that everything keeps still needs a number to compare with.
    assert found(min_protein=0) == ["Oats", "Omelette", "Stew"]
    assert found(meal="dinner", min_protein=20, max_total_minutes=15) == ["Omelette"]
    assert found(query="oat", meal="breakfast", max_calories=500) == ["Oats"]
    assert found(query="oat", meal="dinner") == []

    oats, unknown = claude("search_recipes")["recipes"][::3]
    assert oats["meals"] == ["breakfast"] and "meals" not in unknown
    assert "snack" in claude.fails("search_recipes", meal="brunch")


def test_search_gives_pages(ana: User, claude: Claude) -> None:
    for n in range(mcp_server.PAGE_SIZE + 1):
        make_recipe(ana, f"dish-{n:02}")
    first = claude("search_recipes", query="dish")
    assert (first["total"], first["page"], first["pages"]) == (21, 1, 2)
    assert len(first["recipes"]) == mcp_server.PAGE_SIZE
    assert titles(claude("search_recipes", query="dish", page=2)) == ["Dish 20"]
    assert titles(claude("search_recipes", query="dish", page=3)) == []


def test_even_the_longest_entries_fit_in_what_claude_takes(ana: User, claude: Claude) -> None:
    lines = [{"item": f"{n:03}" + "x" * 97} for n in range(200)]
    for n in range(mcp_server.PAGE_SIZE):
        make_recipe(ana, f"dish-{n:02}", title="T" * 200, ingredients=lines)
    assert len(json.dumps(claude("search_recipes"))) < 100_000


def test_update_replaces_the_content_and_keeps_code_and_photo(ana, claude: Claude) -> None:
    recipe = make_recipe(ana, "bean-stew", photo=("image/jpeg", b"photo"))
    read = claude("get_recipe", id=str(recipe.id))
    saved = claude(
        "update_recipe", id=read["id"], version=read["version"], changes=STEW | {"title": "Chili"}
    )
    assert saved == {
        "id": read["id"],
        "version": read["version"] + 1,
        "title": "Chili",
        "url": f"http://localhost/recipes/chili-{recipe.code}",
    }
    shown = signed_in_client(ana).get(f"/api/recipes/{recipe.address}").json()
    assert shown["title"] == "Chili"
    assert shown["ingredients"] == STEW["ingredients"]
    assert shown["image_url"]


def test_update_with_an_outdated_version_writes_nothing(ana: User, claude: Claude) -> None:
    saved = claude("create_recipe", recipe=STEW)
    browser = signed_in_client(ana)
    in_the_app = browser.put(f"/api/recipes/{saved['id']}", json=STEW | {"title": "From the App"})
    assert in_the_app.status_code == 200

    mine = STEW | {"title": "From Claude"}
    message = claude.fails("update_recipe", id=saved["id"], version=saved["version"], changes=mine)
    assert "Nothing was saved" in message
    assert "Read it again with get_recipe" in message
    read = claude("get_recipe", id=saved["id"])
    assert read["recipe"]["title"] == "From the App"

    claude("update_recipe", id=saved["id"], version=read["version"], changes=mine)
    assert claude("get_recipe", id=saved["id"])["recipe"]["title"] == "From Claude"


def test_update_changes_only_what_is_sent(ana: User, claude: Claude) -> None:
    saved = claude("create_recipe", recipe=STEW | {"nutrition": PER_SERVING})
    expected = STEW | {"nutrition": PER_SERVING}
    values = PER_SERVING | {"calories": 480}
    for version, changes in enumerate(
        (
            {"title": "Chili"},
            {"description": "", "notes": []},
            {"cook_minutes": 0, "instructions": ["Stir."]},
            {"ingredients": [{"item": "bean", "optional": False}], "nutrition": values},
        ),
        start=1,
    ):
        claude("update_recipe", id=saved["id"], version=version, changes=changes)
        expected |= changes
        read = claude("get_recipe", id=saved["id"])
        assert (read["recipe"], read["version"]) == (expected, version + 1)
        assert "nutrition_outdated" not in read

    claude("update_recipe", id=saved["id"], version=5, changes={"remove_nutrition": True})
    del expected["nutrition"]
    assert claude("get_recipe", id=saved["id"])["recipe"] == expected


def test_changes_of_parts_cant_make_a_recipe_too_long(claude: Claude) -> None:
    saved = claude("create_recipe", recipe=STEW | {"notes": ["x" * 4000] * 11})
    long = {"instructions": ["y" * 4000] * 2}
    message = claude.fails("update_recipe", id=saved["id"], version=1, changes=long)
    assert "Nothing was saved" in message and "at most 50000 characters" in message
    read = claude("get_recipe", id=saved["id"])
    assert (read["version"], read["recipe"]["instructions"]) == (1, STEW["instructions"])
    claude("update_recipe", id=saved["id"], version=1, changes=long | {"notes": []})


def test_someone_elses_recipe_looks_like_a_missing_one(web, ana, ben, claude: Claude) -> None:
    theirs = make_recipe(ben, "secret-soup")
    assert claude("search_recipes")["recipes"] == []
    assert claude("search_recipes", query="secret")["total"] == 0

    missing = "00000000-0000-4000-8000-000000000000"
    answers = {claude.fails("get_recipe", id=id) for id in (str(theirs.id), missing, "nonsense")}
    assert len(answers) == 1
    answers = {
        claude.fails("update_recipe", id=id, version=1, changes=STEW)
        for id in (str(theirs.id), missing, "nonsense")
    }
    assert len(answers) == 1
    assert Claude(web, ben)("get_recipe", id=str(theirs.id))["recipe"]["title"] == "Secret Soup"


# --- recipes as cards -----------------------------------------------------------------------------


def noisy_photo() -> bytes:
    """As hard to make small as a photo can be."""
    out = io.BytesIO()
    Image.effect_noise((1600, 1200), 90).convert("RGB").save(out, "JPEG", progressive=True)
    return out.getvalue()


def show(claude: Claude, *recipes: Recipe) -> dict:
    params = {"name": "show_recipes", "arguments": {"ids": [str(recipe.id) for recipe in recipes]}}
    return call_mcp(claude.web, claude.token, "tools/call", params).json()["result"]


def test_the_pages_belong_to_their_tools(web: TestClient, claude: Claude) -> None:
    shown = {
        name: tool["_meta"]["ui"] for name, tool in tools_of(web, claude).items() if "_meta" in tool
    }
    assert set(shown) == {"show_recipes", "show_checklist", "save_checklist"}
    # Only the checklist's button may use it: apps keep it from the model.
    assert {name for name, ui in shown.items() if "visibility" in ui} == {"save_checklist"}
    assert shown["save_checklist"]["visibility"] == ["app"]
    for uri in {ui["resourceUri"] for ui in shown.values()}:
        read = call_mcp(web, claude.token, "resources/read", {"uri": uri}).json()["result"]
        [page] = read["contents"]
        assert page["mimeType"] == "text/html;profile=mcp-app"
        assert "ui/initialize" in page["text"] and "--surface:" in page["text"]
        # It asks for CEPI's address, and loads nothing from elsewhere.
        assert page["_meta"]["ui"]["csp"] == {"resourceDomains": ["http://localhost"]}
        assert not re.search(
            r"""(src|href)="|@import|url\((?!'http://localhost/)|%ORIGIN%""", page["text"]
        )


def test_only_the_cards_get_the_photos(ana: User, claude: Claude) -> None:
    ana_soup = make_recipe(
        ana, "soup", photo=("image/jpeg", image_file("JPEG")), nutrition={**PER_SERVING}
    )
    stew = make_recipe(ana, "stew")
    result = show(claude, stew, ana_soup, stew)
    [text] = result["content"]
    read = json.loads(text["text"])["recipes"]
    assert [recipe["title"] for recipe in read] == ["Stew", "Soup"]  # as asked, each once
    assert "data:" not in text["text"]

    cards = result["_meta"]["cepi/cards"]
    assert cards["language"] == "en"
    photo = cards["recipes"][1].pop("photo")
    assert cards["recipes"] == read
    assert (read[1]["protein"], read[1]["total_minutes"]) == (31.5, 75)
    small = Image.open(io.BytesIO(base64.b64decode(photo.removeprefix("data:image/webp;base64,"))))
    assert (small.format, small.size) == ("WEBP", (40, 30))


def test_the_fullest_cards_fit_in_what_claude_shows(ana: User, claude: Claude) -> None:
    photo = ("image/jpeg", noisy_photo())
    recipes = [make_recipe(ana, f"dish-{n}", title="W" * 200, photo=photo) for n in range(8)]
    result = show(claude, *recipes)
    assert all("photo" in card for card in result["_meta"]["cepi/cards"]["recipes"])
    assert len(json.dumps(result)) < 150_000
    assert "at most 8" in claude.fails("show_recipes", ids=[str(recipes[0].id)] * 9)
    assert "at least 1" in claude.fails("show_recipes", ids=[])


def test_a_broken_photo_only_leaves_out_the_picture(ana: User, claude: Claude) -> None:
    result = show(claude, make_recipe(ana, "soup", photo=("image/jpeg", b"nothing")))
    assert "photo" not in result["_meta"]["cepi/cards"]["recipes"][0]


def test_cards_show_only_what_the_person_can_read(web, ana, ben, claude: Claude) -> None:
    mine, theirs = make_recipe(ana, "soup"), make_recipe(ben, "secret-stew")
    for ids in ([str(theirs.id)], [str(mine.id), str(theirs.id)], ["nonsense"]):
        assert "no recipe with this id" in claude.fails("show_recipes", ids=ids)
    live_together(ana, ben)
    [card] = claude("show_recipes", ids=[str(theirs.id)])["recipes"]
    assert card["title"] == "Secret Stew" and card["owner"]


# --- public recipes -------------------------------------------------------------------------------


def public_id(title: str) -> str:
    with db.new_session() as s:
        found = select(Recipe.id).where(Recipe.title == title, Recipe.dish_key.is_not(None))
        return str(s.scalars(found).one())


def test_public_recipes_come_only_when_asked_for(ana: User, claude: Claude) -> None:
    publish(dish(), dish("soup", "Leek Soup", "Juha od poriluka"))
    make_recipe(ana, "toast")
    assert titles(claude("search_recipes")) == ["Toast"]
    assert claude("search_recipes", query="stew")["total"] == 0

    found = claude("search_recipes", public=True)
    assert sorted(titles(found)) == ["Bean Stew", "Leek Soup"]
    # In the order of the app's page.
    assert titles(found) == [
        card["title"] for card in signed_in_client(ana).get("/api/public").json()
    ]
    [stew] = claude("search_recipes", public=True, query="stew", meal="lunch")["recipes"]
    assert stew["public"] is True and "owner" not in stew
    assert claude("search_recipes", public=True, max_calories=299)["total"] == 0
    assert claude("search_recipes", public=True, min_protein=20)["total"] == 2
    assert "leave out `public`" in claude.fails("search_recipes", public=True, missing="meals")


def test_public_recipes_are_in_the_persons_language(ana: User, claude: Claude) -> None:
    publish(dish())
    english = public_id("Bean Stew")
    signed_in_client(ana).put("/api/me/language", json={"language": "hr"})
    [found] = claude("search_recipes", public=True)["recipes"]
    assert (found["title"], found["language"]) == ("Varivo od graha", "hr")
    for tool, arguments in (
        ("get_recipe", {"id": english}),
        ("show_recipes", {"ids": [english]}),
        ("save_copy", {"id": english}),
    ):
        assert "no recipe with this id" in claude.fails(tool, **arguments)


def test_claude_reads_and_shows_a_public_recipe(ana: User, claude: Claude) -> None:
    publish(dish())
    id = public_id("Bean Stew")
    read = claude("get_recipe", id=id)
    assert read["public"] is True and not {"owner", "version"} & read.keys()
    assert read["recipe"]["instructions"] == ["Cook it."]
    # The link's path is the API's, but for the order of its parts.
    path = urlsplit(read["url"]).path
    assert path.startswith("/recipes/public/bean-stew-")
    shown = signed_in_client(ana).get(path.replace("/recipes/public", "/api/public"))
    assert shown.json()["title"] == "Bean Stew"

    mine = str(make_recipe(ana, "toast").id)
    cards = claude("show_recipes", ids=[id, mine])["recipes"]
    assert [(card["title"], card.get("public")) for card in cards] == [
        ("Bean Stew", True),
        ("Toast", None),
    ]
    assert cards[0]["url"] == read["url"]


def test_claude_saves_a_copy_that_is_the_persons_own(ana: User, claude: Claude) -> None:
    publish(dish())
    id = public_id("Bean Stew")
    with db.new_session() as s:
        s.get_one(Recipe, uuid.UUID(id)).image = RecipeImage(content_type="image/jpeg", data=b"x")
        s.commit()
    saved = claude("save_copy", id=id)
    assert saved["id"] != id and "/public/" not in saved["url"]
    copy = claude("get_recipe", id=saved["id"])
    assert (copy["version"], copy["photo"], "public" in copy) == (1, "yes", False)
    assert copy["recipe"] == claude("get_recipe", id=id)["recipe"]
    claude("update_recipe", id=saved["id"], version=1, changes={"title": "My Stew"})
    assert titles(claude("search_recipes")) == ["My Stew"]
    assert titles(claude("search_recipes", public=True)) == ["Bean Stew"]
    assert "own already" in claude.fails("save_copy", id=saved["id"])


def test_claude_copies_a_members_recipe_but_not_a_strangers(ana, ben, claude: Claude) -> None:
    theirs = str(make_recipe(ben, "soup").id)
    assert "no recipe with this id" in claude.fails("save_copy", id=theirs)
    live_together(ana, ben)
    saved = claude("save_copy", id=theirs)
    assert "owner" not in claude("get_recipe", id=saved["id"])


def test_nobody_changes_a_public_recipe(photo_claude: Claude) -> None:
    publish(dish())
    id = public_id("Bean Stew")
    changes = {"title": "Mine Now"}
    for message in (
        photo_claude.fails("update_recipe", id=id, version=1, changes=changes),
        photo_claude.fails("generate_photo", id=id),
    ):
        assert "public recipe" in message and "save_copy" in message
    assert photo_claude("get_recipe", id=id)["recipe"]["title"] == "Bean Stew"


# --- nutrition ------------------------------------------------------------------------------------

PER_SERVING = {"calories": 520, "protein": 31.5, "carbs": 60, "fat": 12}


def test_claude_saves_a_recipe_with_its_nutrition(ana: User, claude: Claude) -> None:
    saved = claude("create_recipe", recipe=STEW | {"nutrition": PER_SERVING})
    read = claude("get_recipe", id=saved["id"])
    assert read["recipe"] == STEW | {"nutrition": PER_SERVING}
    assert "nutrition_outdated" not in read
    [card] = signed_in_client(ana).get("/api/recipes").json()
    assert card["nutrition"] == PER_SERVING | {"outdated": False}


def test_nutrition_is_outdated_until_new_or_the_same_values_are_sent(claude: Claude) -> None:
    saved = claude("create_recipe", recipe=STEW | {"nutrition": PER_SERVING})

    def outdated() -> bool:
        return claude("get_recipe", id=saved["id"]).get("nutrition_outdated", False)

    claude("update_recipe", id=saved["id"], version=1, changes={"servings": 8})
    assert outdated()
    claude("update_recipe", id=saved["id"], version=2, changes={"title": "Chili"})
    assert outdated()
    claude("update_recipe", id=saved["id"], version=3, changes={"nutrition": PER_SERVING})
    assert not outdated()


def test_claude_finds_and_fills_in_what_is_missing_and_changes_nothing_else(
    ana: User, claude: Claude
) -> None:
    recipe = make_recipe(ana, "old-stew", photo=("image/jpeg", b"photo"), notes=["Good."])
    make_recipe(ana, "done", nutrition=PER_SERVING)
    outdated = claude("create_recipe", recipe=STEW | {"nutrition": PER_SERVING})
    claude("update_recipe", id=outdated["id"], version=1, changes={"servings": 2})
    browser = signed_in_client(ana)
    before = browser.get(f"/api/recipes/{recipe.address}").json()

    found = claude("search_recipes", missing="nutrition")
    assert titles(found) == ["Bean Stew", "Old Stew"]
    assert found["recipes"][0]["nutrition_outdated"] is True
    assert "nutrition" not in found["recipes"][1]
    assert titles(claude("search_recipes", query="old", missing="nutrition")) == ["Old Stew"]

    for entry in found["recipes"]:
        version = claude("get_recipe", id=entry["id"])["version"]
        changes = {"nutrition": PER_SERVING}
        result = claude("update_recipe", id=entry["id"], version=version, changes=changes)
        assert result["version"] == version + 1

    assert claude("search_recipes", missing="nutrition")["total"] == 0
    after = browser.get(f"/api/recipes/{recipe.address}").json()
    assert after == before | {"nutrition": PER_SERVING | {"outdated": False}}


def test_claude_saves_changes_and_fills_in_meals(ana: User, claude: Claude) -> None:
    saved = claude("create_recipe", recipe=STEW | {"meals": ["dinner", "lunch", "dinner"]})
    id = saved["id"]

    def read() -> dict:
        return claude("get_recipe", id=id)["recipe"]

    assert read() == STEW | {"meals": ["lunch", "dinner"]}  # in the order of a day
    claude("update_recipe", id=id, version=1, changes={"title": "Chili"})
    assert read()["meals"] == ["lunch", "dinner"]
    claude("update_recipe", id=id, version=2, changes={"meals": ["snack"]})
    assert read() == STEW | {"title": "Chili", "meals": ["snack"]}
    wrong = {"meals": ["snack", "brunch"]}
    assert "meals" in claude.fails("update_recipe", id=id, version=3, changes=wrong)
    assert "meals" in claude.fails("create_recipe", recipe=STEW | wrong)
    claude("update_recipe", id=id, version=3, changes={"meals": []})
    assert "meals" not in read()


def test_claude_finds_what_lacks_meals_nutrition_or_either(ana: User, claude: Claude) -> None:
    make_recipe(ana, "both", nutrition=PER_SERVING, meals=["lunch"])
    make_recipe(ana, "fed", nutrition=PER_SERVING)
    make_recipe(ana, "neither")
    make_recipe(ana, "timed", meals=["lunch"])

    def missing(what: str) -> list[str]:
        return titles(claude("search_recipes", missing=what))

    assert missing("meals") == ["Fed", "Neither"]
    assert missing("nutrition") == ["Neither", "Timed"]
    assert missing("either") == ["Fed", "Neither", "Timed"]
    [fed, _] = claude("search_recipes", missing="meals")["recipes"]
    claude("update_recipe", id=fed["id"], version=1, changes={"meals": ["dinner"]})
    assert missing("either") == ["Neither", "Timed"]
    assert "nutrition_outdated" not in claude("get_recipe", id=fed["id"])


def test_the_new_filters_find_only_what_the_person_can_read(
    web, ana: User, ben: User, claude: Claude
) -> None:
    theirs = make_recipe(ben, "toast", nutrition=PER_SERVING, meals=["breakfast"])
    make_recipe(ben, "plain")
    fitting = {"meal": "breakfast", "max_calories": 600, "min_protein": 20}
    assert claude("search_recipes", **fitting)["total"] == 0

    live_together(ana, ben)

    [found] = claude("search_recipes", **fitting)["recipes"]
    assert (found["title"], found["owner"], found["meals"]) == ("Toast", "ben", ["breakfast"])
    # Only what the person can fill in themself, and change.
    for what in ("meals", "nutrition", "either"):
        assert claude("search_recipes", missing=what)["total"] == 0
    changes = {"meals": ["snack"]}
    message = claude.fails("update_recipe", id=str(theirs.id), version=1, changes=changes)
    assert "Nothing was changed: this recipe belongs to ben" in message


def test_nutrition_is_checked(ana: User, claude: Claude) -> None:
    id = str(make_recipe(ana, "stew").id)
    wrong = {"nutrition": {"calories": 500, "protein": -1}}
    message = claude.fails("update_recipe", id=id, version=1, changes=wrong)
    assert "nutrition.protein" in message and "nutrition.fat" in message
    assert "nutrition" not in claude("get_recipe", id=id)["recipe"]


# --- languages ------------------------------------------------------------------------------------


def test_claude_is_told_which_language_to_write_in(web: TestClient, ana: User) -> None:
    claude = Claude(web, ana)
    told = initialize(web, claude)["instructions"]
    assert "Talk in the language the person uses" in told
    assert "in the `language` that get_overview gives, unless they ask for another" in told
    assert claude("get_overview", only=["preferences"])["language"] == "en"
    signed_in_client(ana).put("/api/me/language", json={"language": "hr"})
    assert claude("get_overview", only=["groceries"])["language"] == "hr"

    content = tools_of(web, claude)["create_recipe"]["inputSchema"]["$defs"]
    assert "language" in content["RecipeContent"]["required"]
    assert (
        "in the recipe's language"
        in (content["NewIngredientLine"]["properties"]["item"]["description"])
    )


def test_claude_writes_and_corrects_the_language_of_a_recipe(claude: Claude) -> None:
    without = {key: value for key, value in STEW.items() if key != "language"}
    assert "language" in claude.fails("create_recipe", recipe=without)

    saved = claude("create_recipe", recipe=STEW | {"title": "Varivo od graha", "language": "hr"})
    assert "/varivo-od-graha-" in saved["url"]
    read = lambda: claude("get_recipe", id=saved["id"])["recipe"]  # noqa: E731
    assert read()["language"] == "hr"
    claude("update_recipe", id=saved["id"], version=1, changes={"servings": 6})
    assert read()["language"] == "hr"  # a change that doesn't mention it keeps it
    claude("update_recipe", id=saved["id"], version=2, changes={"language": "en"})
    assert read()["language"] == "en"
    [found] = claude("search_recipes", query="varivo")["recipes"]
    assert found["language"] == "en"


@pytest.mark.parametrize("query", ["češnjak", "cesnjak", "ČEŠNJAK", "duveč", "Đuveč", "zgnjecen"])
def test_search_finds_words_with_and_without_their_accents(ana, claude: Claude, query) -> None:
    lines = [{"item": "češnjak"}]
    make_recipe(ana, "duvec", title="Đuveč", language="hr", ingredients=lines)
    make_recipe(ana, "toast")
    found = claude("search_recipes", query=query)["recipes"]
    assert [recipe["title"] for recipe in found] == ([] if query == "zgnjecen" else ["Đuveč"])


# --- generated photos -----------------------------------------------------------------------------


def test_photos_are_offered_only_with_a_key(photo_claude: Claude) -> None:
    told = initialize(photo_claude.web, photo_claude)["instructions"]
    assert told == mcp_server.instructions(photos=True)
    assert "only when they asked or said yes" in told
    tool = tools_of(photo_claude.web, photo_claude)["generate_photo"]
    assert tool["annotations"]["readOnlyHint"] is False
    assert set(tool["inputSchema"]["properties"]) == {"id", "wish"}
    assert tool["inputSchema"]["required"] == ["id"]


def test_claude_starts_a_photo_and_sees_it_later(ana, image_model, photo_claude: Claude) -> None:
    saved = photo_claude("create_recipe", recipe=STEW)
    started = photo_claude("generate_photo", id=saved["id"], wish="in a black pan")
    assert started == {"photo": "being made", "url": saved["url"], "left_this_month": 29}
    assert image_model.requests == []  # it answered without waiting for the picture
    assert photo_claude("get_recipe", id=saved["id"])["photo"] == "being made"
    assert "already being made" in photo_claude.fails("generate_photo", id=saved["id"])

    image_model.work()
    assert "in a black pan" in image_model.requests[0]
    assert photo_claude("get_recipe", id=saved["id"])["photo"] == "yes"
    assert signed_in_client(ana).get("/api" + urlsplit(saved["url"]).path).json()["image_url"]
    assert "already has a photo" in photo_claude.fails("generate_photo", id=saved["id"])
    assert len(image_model.requests) == 1


def test_claude_sees_why_a_photo_failed(image_model, photo_claude: Claude) -> None:
    saved = photo_claude("create_recipe", recipe=STEW)
    image_model.answer = ImageRefused("refused: safety")
    photo_claude("generate_photo", id=saved["id"])
    image_model.work()
    read = photo_claude("get_recipe", id=saved["id"])
    assert read["photo"] == "failed"
    assert "wouldn't make this photo" in read["photo_problem"]


def test_claude_cant_go_over_the_quota_or_to_others(
    ana, ben, image_model, photo_claude: Claude
) -> None:
    mine, theirs = make_recipe(ana, "mine"), make_recipe(ben, "theirs")
    missing = "00000000-0000-4000-8000-000000000000"
    answers = {
        photo_claude.fails("generate_photo", id=id) for id in (str(theirs.id), missing, "nonsense")
    }
    assert len(answers) == 1
    with db.new_session() as s:
        for _ in range(30):
            s.add(PhotoGeneration(user_id=ana.id, status="done", started_at=datetime.now(UTC)))
        s.commit()
    assert "are used up" in photo_claude.fails("generate_photo", id=str(mine.id))
    assert image_model.jobs == []


# --- preferences ----------------------------------------------------------------------------------


def preferences(claude: Claude) -> dict:
    answer = claude("get_overview", only=["preferences"])
    assert set(answer) == {"language", "preferences"}
    return answer["preferences"]


def test_preferences_are_shared_with_the_app(ana: User, claude: Claude) -> None:
    browser = signed_in_client(ana)
    assert preferences(claude) == {"version": 0, "text": ""}
    assert browser.get("/api/preferences").json() == {"text": ""}

    assert claude("update_preferences", version=0, text="- No coriander") == {"version": 1}
    assert browser.get("/api/preferences").json() == {"text": "- No coriander"}

    response = browser.put("/api/preferences", json={"text": "- No coriander\n- More fish"})
    assert response.status_code == 200
    assert preferences(claude) == {"version": 2, "text": "- No coriander\n- More fish"}


def test_preferences_with_an_outdated_version_are_not_saved(ana: User, claude: Claude) -> None:
    signed_in_client(ana).put("/api/preferences", json={"text": "From the app"})
    message = claude.fails("update_preferences", version=0, text="From Claude")
    assert "Nothing was saved" in message
    assert "Read them again with get_overview" in message
    assert preferences(claude)["text"] == "From the app"


def test_preferences_are_private_and_limited(web, ana, ben, claude: Claude, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    claude("update_preferences", version=0, text="Only for Ana")
    assert preferences(Claude(web, ben))["text"] == ""
    assert web.get("/api/preferences").status_code == 401
    assert web.put("/api/preferences", json={"text": "x"}).status_code == 401

    browser = signed_in_client(ana)
    for wrong in ("x" * 20_001, "null \x00 character"):
        assert browser.put("/api/preferences", json={"text": wrong}).status_code == 422
        assert "text" in claude.fails("update_preferences", version=1, text=wrong)
    assert preferences(claude)["text"] == "Only for Ana"
    assert "Only for Ana" not in caplog.text


# --- the household --------------------------------------------------------------------------------


def test_claude_finds_and_reads_the_members_recipes(web, ana, ben, claude: Claude) -> None:
    pie = make_recipe(ana, "bean-pie")
    stew = make_recipe(ben, "bean-stew", photo=("image/jpeg", b"photo"))
    live_together(ana, ben)

    found = claude("search_recipes", query="bean")["recipes"]
    assert [(entry["title"], entry.get("owner")) for entry in found] == [
        ("Bean Pie", None),
        ("Bean Stew", "ben"),
    ]
    read = claude("get_recipe", id=str(stew.id))
    assert (read["owner"], read["photo"]) == ("ben", "yes")
    assert read["recipe"]["title"] == "Bean Stew"
    assert read["url"] == f"http://localhost/recipes/{stew.address}"
    assert "version" not in read
    assert "owner" not in claude("get_recipe", id=str(pie.id))

    move_out(ben)
    assert titles(claude("search_recipes")) == ["Bean Pie"]
    assert "no recipe with this id" in claude.fails("get_recipe", id=str(stew.id))
    assert titles(Claude(web, ben)("search_recipes")) == ["Bean Stew"]


def test_a_public_link_doesnt_bring_a_recipe_to_claude(ana, ben, claude: Claude) -> None:
    tart = make_recipe(ben, "tart")
    signed_in_client(ben).post(f"/api/recipes/{tart.id}/sharing/link")
    assert claude("search_recipes")["total"] == 0
    assert "no recipe with this id" in claude.fails("get_recipe", id=str(tart.id))


def test_claude_cant_change_a_members_recipe_and_hears_why(
    ana, ben, image_model, photo_claude: Claude
) -> None:
    stew = make_recipe(ben, "bean-stew")
    live_together(ana, ben)
    before = signed_in_client(ben).get(f"/api/recipes/{stew.address}").json()

    for message in (
        photo_claude.fails("update_recipe", id=str(stew.id), version=1, changes=STEW),
        photo_claude.fails("generate_photo", id=str(stew.id)),
    ):
        assert "Nothing was changed: this recipe belongs to ben" in message
        assert "keep a copy" in message and "save_copy" in message
    assert signed_in_client(ben).get(f"/api/recipes/{stew.address}").json() == before
    assert image_model.jobs == []

    # How a try of the owner's stands is only for the owner.
    signed_in_client(ben).post(f"/api/recipes/{stew.id}/image/generate", json={"wish": ""})
    assert photo_claude("get_recipe", id=str(stew.id))["photo"] == "none"


def test_nutrition_in_a_household(ana, ben, claude: Claude) -> None:
    make_recipe(ana, "bean-pie")
    values = {"calories": 520, "protein": 31, "carbs": 60, "fat": 12}
    stew = make_recipe(ben, "bean-stew", nutrition=values)
    make_recipe(ben, "bean-dip")
    live_together(ana, ben)

    # Only what the person can fill in themself.
    assert titles(claude("search_recipes", missing="nutrition")) == ["Bean Pie"]
    assert claude("get_recipe", id=str(stew.id))["recipe"]["nutrition"] == values
    changes = {"nutrition": values}
    message = claude.fails("update_recipe", id=str(stew.id), version=1, changes=changes)
    assert "Nothing was changed: this recipe belongs to ben" in message


def test_claude_reads_the_members_preferences_and_changes_only_the_persons_own(
    web, ana, ben, claude: Claude
) -> None:
    signed_in_client(ben).put("/api/preferences", json={"text": "- No meat"})
    assert preferences(claude) == {"version": 0, "text": ""}
    live_together(ana, ben)

    read = preferences(claude)
    assert read == {"version": 0, "text": "", "others": [{"name": "ben", "text": "- No meat"}]}
    claude("update_preferences", version=0, text="- More fish")

    bens = preferences(Claude(web, ben))
    assert (bens["text"], bens["version"]) == ("- No meat", 1)
    assert bens["others"] == [{"name": "ana", "text": "- More fish"}]
    # The app shows each person only their own.
    assert signed_in_client(ana).get("/api/preferences").json() == {"text": "- More fish"}

    move_out(ben, removed_by=ana)
    assert preferences(claude) == {"version": 1, "text": "- More fish"}
    assert preferences(Claude(web, ben)) == {"version": 1, "text": "- No meat"}


# --- what a suggestion needs ----------------------------------------------------------------------


def test_one_call_gives_what_a_suggestion_needs(
    web: TestClient, ana: User, ben: User, claude: Claude, caplog
) -> None:
    caplog.set_level(logging.DEBUG)
    bens = Claude(web, ben)
    assert claude("get_overview") == {
        "language": "en",
        "preferences": {"version": 0, "text": ""},
        "groceries": {"to_buy": {}, "usual": [], "left_out": [], "url": GROCERIES},
    }
    live_together(ana, ben)
    claude("update_preferences", version=0, text="- More fish")
    bens("update_preferences", version=0, text="- No meat")
    bens(
        "update_groceries",
        to_buy=[{"name": "leek", "amount": 2, "unit": "piece"}, {"name": "milk"}],
        usual=["milk", "coffee"],
    )
    soup = make_recipe(ben, "soup", ingredients=[{"item": "salt"}, {"item": "leek"}])
    leave = [{"name": "salt"}, {"name": "leek"}]
    left = signed_in_client(ben).post(
        f"/api/groceries/recipes/{soup.id}", json={"servings": 2, "leave": leave}
    )
    assert left.status_code == 200
    shared = {
        "language": "en",
        "groceries": {
            "to_buy": {
                "produce": [{"name": "leek", "amount": "2 piece"}],
                "dairy and eggs": [{"name": "milk"}],
            },
            "usual": ["milk", "coffee"],
            "left_out": ["leek", "salt"],
            "url": GROCERIES,
        },
    }
    assert claude("get_overview") == {
        "preferences": {
            "version": 1,
            "text": "- More fish",
            "others": [{"name": "ben", "text": "- No meat"}],
        },
        **shared,
    }
    assert bens("get_overview")["groceries"] == shared["groceries"]

    assert claude("get_overview", only=["groceries"]) == shared
    assert set(claude("get_overview", only=["preferences"])) == {"language", "preferences"}
    assert "leek" not in caplog.text


def test_what_doesnt_fit_in_one_answer_is_named(
    claude: Claude, monkeypatch: pytest.MonkeyPatch
) -> None:
    claude("update_groceries", to_buy=[{"name": "rice"}])
    monkeypatch.setattr(mcp_server, "MAX_ANSWER", 50)
    answer = claude("get_overview")
    assert set(answer) == {"language", "preferences", "read_with_only"}
    assert answer["read_with_only"] == ["groceries"]
    assert set(claude("get_overview", only=["groceries"])) == {"language", "groceries"}


# --- the groceries --------------------------------------------------------------------------------


def groceries_of(claude: Claude) -> dict[str, str | None]:
    """What is to buy, with amounts."""
    found = claude("get_overview", only=["groceries"])["groceries"]["to_buy"]
    return {each["name"]: each.get("amount") for items in found.values() for each in items}


def test_claude_says_what_was_bought(ana: User, claude: Claude) -> None:
    claude("update_groceries", to_buy=[{"name": "leek"}, {"name": "rice"}])
    done = claude("update_groceries", bought=["Leek", "sugar"])
    assert done == {"bought": ["leek"], "not_found": ["sugar"], "url": GROCERIES}
    assert groceries_of(claude) == {"rice": None}
    items = signed_in_client(ana).get("/api/groceries").json()["items"]
    assert {each["name"]: each["to_buy"] for each in items} == {"leek": False, "rice": True}


def test_claude_changes_several_groceries_in_one_call(ana: User, claude: Claude) -> None:
    added = claude(
        "update_groceries",
        to_buy=[
            {"name": "Egg", "amount": 6, "unit": "piece", "note": "free range"},
            {"name": "gift wrap", "section": "household"},
            {"name": "leek"},
        ],
    )
    assert added == {
        "added": ["egg", "gift wrap", "leek"],
        "to_buy": [
            {"name": "leek"},
            {"name": "egg", "amount": "6 piece", "note": "free range"},
            {"name": "gift wrap"},
        ],
        "url": GROCERIES,
    }
    amounts = [{"amount": 200, "unit": "g"}, {"amount": 1, "unit": "piece"}]
    changed = claude(
        "update_groceries",
        to_buy=[{"name": "rice"}, {"name": "egg", "amount": 4, "unit": "piece"}],
        change=[{"name": "leek", "amounts": amounts}, {"name": "saffron", "note": "x"}],
        remove=["gift wrap", "sugar"],
    )
    assert changed == {
        "added": ["rice"],
        "to_buy": [
            {"name": "leek", "amount": "200 g + 1 piece"},
            {"name": "egg", "amount": "10 piece", "note": "free range"},
            {"name": "rice"},
        ],
        "removed": ["gift wrap"],
        "not_found": ["sugar", "saffron"],
        "url": GROCERIES,
    }
    expected = {"leek": "200 g + 1 piece", "egg": "10 piece", "rice": None}
    assert groceries_of(claude) == expected
    shown = signed_in_client(ana).get("/api/groceries").json()["items"]
    assert [each["name"] for each in shown] == ["leek", "egg", "rice"]

    # What was ticked off isn't to buy.
    leek = shown[0] | {"ticked": True}
    tick = {key: leek[key] for key in ("id", "version", "ticked")}
    signed_in_client(ana).post("/api/groceries/ticks", json={"ticks": [tick]})
    assert set(groceries_of(claude)) == {"egg", "rice"}


def test_claude_changes_what_is_usual(claude: Claude) -> None:
    claude("update_groceries", to_buy=[{"name": "milk"}], usual=["Milk", "coffee"])
    assert claude("get_overview")["groceries"]["usual"] == ["milk", "coffee"]
    changed = claude("update_groceries", usual=["egg"], not_usual=["milk", "tea"])
    assert changed == {
        "usual": ["egg"],
        "not_usual": ["milk"],
        "not_found": ["tea"],
        "url": GROCERIES,
    }
    assert claude("get_overview")["groceries"]["usual"] == ["egg", "coffee"]
    assert groceries_of(claude) == {"milk": None}


def test_claude_uses_the_groceries_of_the_household_its_person_is_in(
    web: TestClient, ana: User, ben: User, claude: Claude
) -> None:
    bens = Claude(web, ben)
    claude("update_groceries", to_buy=[{"name": "rice"}])
    assert groceries_of(bens) == {}
    assert bens("update_groceries", remove=["rice"]) == {
        "not_found": ["rice"],
        "url": GROCERIES,
    }
    live_together(ana, ben)
    bens("update_groceries", to_buy=[{"name": "leek"}])
    assert groceries_of(claude) == groceries_of(bens) == {"leek": None, "rice": None}
    move_out(ben)
    assert groceries_of(bens) == {}
    assert groceries_of(claude) == {"leek": None, "rice": None}


def test_a_grocery_change_that_is_refused_changes_nothing(claude: Claude, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    good = {"name": "truffle"}
    twice = claude.fails("update_groceries", to_buy=[good], remove=["Truffle"])
    assert "Nothing was changed. Say only one thing about each item." in twice
    assert "unit" in claude.fails("update_groceries", to_buy=[good | {"amount": 2}])
    assert "section" in claude.fails("update_groceries", to_buy=[good | {"section": "attic"}])
    claude("update_groceries", to_buy=[{"name": f"item {n}"} for n in range(300)])
    assert "at most 300 items" in claude.fails("update_groceries", to_buy=[good])
    assert len(groceries_of(claude)) == 300
    assert "truffle" not in caplog.text and "item 7" not in caplog.text


def test_the_fullest_groceries_fit_in_what_claude_takes(claude: Claude) -> None:
    many = [
        {"name": f"{n:03}" + "n" * 97, "amount": 1000, "unit": "piece", "note": "x" * 100}
        for n in range(300)
    ]
    # These have no limit; a hundred with names this long is far more than anyone has.
    usual = [f"{n:03}" + "u" * 97 for n in range(100)]
    claude("update_groceries", to_buy=many, usual=usual)
    # Claude Code takes 25,000 tokens; a token is 3 characters or more in such text.
    assert len(claude._call("get_overview", {"only": ["groceries"]})[1]) < 90_000


# --- recipes on the groceries ---------------------------------------------------------------------


def test_claude_adds_what_recipes_need_in_one_call(ana: User, claude: Claude) -> None:
    stew = claude("create_recipe", recipe=STEW)["id"]  # for 4
    publish(dish())  # for 4: 400 g of bean, and salt
    done = claude(
        "update_groceries",
        recipes=[{"id": stew, "servings": 2}, {"id": public_id("Bean Stew")}],
        leave=["salt"],
        to_buy=[{"name": "milk"}],
    )
    assert groceries_of(claude) == {"bean": "650 g", "onion": "0.75 piece", "milk": None}
    assert sorted(done["added"]) == ["bean", "milk", "onion"]
    assert done["not_added"] == ["salt"]

    # What was at home the last time stays out, unless they need it.
    again = {"recipes": [{"id": public_id("Bean Stew")}]}
    assert claude("update_groceries", **again)["not_added"] == ["salt"]
    assert "not_added" not in claude("update_groceries", **again, take=["salt"])
    assert "salt" in groceries_of(claude)
    assert "not_added" not in claude("update_groceries", **again)


def test_recipes_and_other_changes_are_made_together_or_not_at_all(ben, claude: Claude) -> None:
    theirs = str(make_recipe(ben, "soup").id)
    message = claude.fails("update_groceries", recipes=[{"id": theirs}], to_buy=[{"name": "tea"}])
    assert "no recipe with this id" in message
    claude("update_groceries", to_buy=[{"name": f"thing {n}"} for n in range(299)])
    stew = claude("create_recipe", recipe=STEW)["id"]
    assert "at most 300" in claude.fails("update_groceries", recipes=[{"id": stew}])
    assert len(groceries_of(claude)) == 299


# --- the checklist --------------------------------------------------------------------------------


def save(claude: Claude, shown: dict, **ticked) -> dict:
    """Presses the button of a checklist."""
    recipes = [{"id": each["id"], "servings": each["servings"]} for each in shown["recipes"]]
    saved = claude("save_checklist", checklist=shown["id"], recipes=recipes, **ticked)
    assert saved.pop("url") == GROCERIES
    return saved


def seen(shown: dict, *names: str) -> list[dict]:
    """These items of the list, unticked."""
    return [
        {"name": each["name"], "version": each["version"]}
        for each in shown["on_list"]
        if each["name"] in names
    ]


def test_the_checklist_has_all_that_could_be_to_buy(ana: User, claude: Claude) -> None:
    stew = claude("create_recipe", recipe=STEW)["id"]  # for 4
    publish(dish())  # for 4: 400 g of bean, and salt
    claude(
        "update_groceries",
        to_buy=[{"name": "onion", "amount": 200, "unit": "g"}, {"name": "milk"}, {"name": "tea"}],
        usual=["milk", "coffee", "onion"],
    )
    claude("update_groceries", bought=["tea"])
    recipes = [{"id": stew, "servings": 2}, {"id": public_id("Bean Stew")}]
    shown = claude("show_checklist", recipes=recipes)
    assert [(each["title"], each["servings"]) for each in shown["recipes"]] == [
        ("Bean Stew", 2),
        ("Bean Stew", 4),
    ]
    assert shown["on_list"] == [
        {"name": "onion", "amounts": [{"amount": 200, "unit": "g"}], "version": 1},
        {"name": "milk", "version": 1},
    ]
    assert shown["needed"] == [
        {"name": "bean", "amounts": [{"amount": 650, "unit": "g"}]},
        {"name": "onion", "amounts": [{"amount": 0.75, "unit": "piece"}]},
        {"name": "salt"},  # one recipe can do without, the other can't
    ]
    assert shown["usual"] == ["coffee"]  # the others are there already
    assert (shown["language"], shown["url"]) == ("en", GROCERIES)
    assert set(groceries_of(claude)) == {"milk", "onion"}  # showing it changes nothing


def test_saving_adds_what_is_ticked_and_takes_off_the_rest(claude: Claude) -> None:
    stew = claude("create_recipe", recipe=STEW)["id"]
    claude("update_groceries", to_buy=[{"name": "egg"}, {"name": "milk"}], usual=["coffee"])
    recipes = [{"id": stew, "servings": 8}]
    shown = claude("show_checklist", recipes=recipes)
    saved = save(
        claude,
        shown,
        take=["bean"],
        leave=["onion", "salt"],
        usual=["coffee"],
        at_home=seen(shown, "egg"),
    )
    assert saved == {"added": ["bean", "coffee"], "removed": ["egg"], "to_buy": 3}
    assert groceries_of(claude) == {"bean": "1000 g", "coffee": None, "milk": None}

    again = claude("show_checklist", recipes=recipes)
    left_out = [each["name"] for each in again["needed"] if each.get("left_out")]
    assert left_out == ["onion"]  # salt is optional anyway
    # What was taken off the list is at home too.
    assert "egg" in claude("get_overview")["groceries"]["left_out"]


def test_an_item_on_the_list_that_a_recipe_needs_too(claude: Claude) -> None:
    stew = claude("create_recipe", recipe=STEW)["id"]
    claude("update_groceries", to_buy=[{"name": "bean", "amount": 100, "unit": "g"}])
    shown = claude("show_checklist", recipes=[{"id": stew}])
    save(claude, shown, take=["bean"], leave=["onion", "salt"])
    assert groceries_of(claude) == {"bean": "600 g"}
    shown = claude("show_checklist", recipes=[{"id": stew}])
    saved = save(claude, shown, leave=["bean", "onion", "salt"], at_home=seen(shown, "bean"))
    assert saved == {"removed": ["bean"], "to_buy": 0}
    assert groceries_of(claude) == {}


def test_what_someone_needs_since_the_checklist_was_shown_stays(claude: Claude) -> None:
    claude("update_groceries", to_buy=[{"name": "egg"}, {"name": "milk"}, {"name": "tea"}])
    shown = claude("show_checklist")
    claude("update_groceries", to_buy=[{"name": "egg", "amount": 6, "unit": "piece"}])
    claude("update_groceries", bought=["tea"])
    saved = save(claude, shown, at_home=seen(shown, "egg", "milk", "tea"))
    assert saved == {"removed": ["milk"], "to_buy": 1}
    assert groceries_of(claude) == {"egg": "6 piece"}


def test_a_checklist_is_saved_only_once(claude: Claude) -> None:
    stew = claude("create_recipe", recipe=STEW)["id"]
    shown = claude("show_checklist", recipes=[{"id": stew}])
    ticked = {"take": ["bean", "onion"], "leave": ["salt"]}
    save(claude, shown, **ticked)
    before = groceries_of(claude)
    assert save(claude, shown, **ticked) == {"saved_before": True, "to_buy": 2}
    assert groceries_of(claude) == before


def test_a_refused_checklist_can_be_saved_later(claude: Claude) -> None:
    claude("update_groceries", to_buy=[{"name": f"thing {n}"} for n in range(300)], usual=["tea"])
    shown = claude("show_checklist")
    message = claude.fails("save_checklist", checklist=shown["id"], usual=["tea"])
    assert "at most 300 items" in message
    saved = save(claude, shown, usual=["tea"], at_home=seen(shown, "thing 1"))
    assert saved == {"added": ["tea"], "removed": ["thing 1"], "to_buy": 300}


def test_a_checklist_has_only_what_the_person_can_read(web, ana, ben, claude: Claude) -> None:
    theirs = [{"id": str(make_recipe(ben, "soup").id), "servings": 2}]
    Claude(web, ben)("update_groceries", to_buy=[{"name": "secret truffle"}])
    some_id = "00000000-0000-4000-8000-000000000000"
    assert "no recipe with this id" in claude.fails("show_checklist", recipes=theirs)
    assert "no recipe with this id" in claude.fails(
        "save_checklist", checklist=some_id, recipes=theirs, take=["pasta"]
    )
    home = [{"name": "secret truffle", "version": 1}]
    assert claude("save_checklist", checklist=some_id, at_home=home)["to_buy"] == 0
    assert set(groceries_of(Claude(web, ben))) == {"secret truffle"}
    live_together(ana, ben)
    assert claude("show_checklist", recipes=theirs)["needed"]


def test_an_empty_or_endless_checklist_isnt_shown(ana: User, claude: Claude) -> None:
    assert "nothing to go through" in claude.fails("show_checklist")
    for part in range(3):
        names = [f"{part} {n} {'x' * 90}" for n in range(300)]
        claude("update_groceries", usual=names)
    assert "too long for one checklist" in claude.fails("show_checklist")
