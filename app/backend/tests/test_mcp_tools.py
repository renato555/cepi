"""The MCP's tools, called over HTTP with a connected app's token."""

import json
import logging
import uuid
from datetime import UTC, datetime
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from helpers import (
    FakeImageModel,
    call_mcp,
    connect,
    live_together,
    make_recipe,
    move_out,
    signed_in_client,
)
from sqlalchemy import func, select

from cepi_api import db, mcp_server
from cepi_api.gemini import ImageRefused
from cepi_api.models import PhotoGeneration, Recipe, User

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
                }
            ],
        },
        {"item": "salt", "note": "to taste", "optional": True},
    ],
    "instructions": ["Fry the base.", "Simmer."],
    "notes": ["Better the next day."],
}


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
    assert len(mcp_server.instructions(photos=True)) < 4096  # Claude Code cuts off the rest


def test_these_are_all_the_tools_and_none_deletes_or_shares_a_recipe(
    web: TestClient, claude: Claude
) -> None:
    tools = tools_of(web, claude)
    assert set(tools) == {
        "search_recipes",
        "get_recipe",
        "create_recipe",
        "update_recipe",
        "set_nutrition",
        "get_preferences",
        "update_preferences",
        "get_log",
        "add_log_entry",
        "update_log_entry",
        "delete_log_entry",
        "set_targets",
        "get_pantry",
        "update_pantry",
        "get_meal_plan",
        "update_meal_plan",
        "get_shopping_list",
        "get_planned_needs",
        "add_planned_days",
        "follow_meal_plan",
        "update_shopping_list",
        "finish_shopping",
    }
    read_only = {name for name, tool in tools.items() if tool["annotations"]["readOnlyHint"]}
    assert read_only == {
        "search_recipes",
        "get_recipe",
        "get_preferences",
        "get_log",
        "get_pantry",
        "get_meal_plan",
        "get_shopping_list",
        "get_planned_needs",
    }

    # How to write a recipe comes from the one definition of it.
    content = tools["create_recipe"]["inputSchema"]["$defs"]
    assert "title case" in content["RecipeContent"]["properties"]["title"]["description"]
    assert "lowercase singular" in content["NewIngredientLine"]["properties"]["item"]["description"]
    change = tools["update_pantry"]["inputSchema"]["$defs"]["ItemChange"]["properties"]
    assert "lowercase singular" in change["name"]["description"]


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
        "update_recipe", id=read["id"], version=read["version"], recipe=STEW | {"title": "Chili"}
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
    message = claude.fails("update_recipe", id=saved["id"], version=saved["version"], recipe=mine)
    assert "Nothing was saved" in message
    assert "Read it again with get_recipe" in message
    read = claude("get_recipe", id=saved["id"])
    assert read["recipe"]["title"] == "From the App"

    claude("update_recipe", id=saved["id"], version=read["version"], recipe=mine)
    assert claude("get_recipe", id=saved["id"])["recipe"]["title"] == "From Claude"


def test_someone_elses_recipe_looks_like_a_missing_one(web, ana, ben, claude: Claude) -> None:
    theirs = make_recipe(ben, "secret-soup")
    assert claude("search_recipes")["recipes"] == []
    assert claude("search_recipes", query="secret")["total"] == 0

    missing = "00000000-0000-4000-8000-000000000000"
    answers = {claude.fails("get_recipe", id=id) for id in (str(theirs.id), missing, "nonsense")}
    assert len(answers) == 1
    answers = {
        claude.fails("update_recipe", id=id, version=1, recipe=STEW)
        for id in (str(theirs.id), missing, "nonsense")
    }
    assert len(answers) == 1
    assert Claude(web, ben)("get_recipe", id=str(theirs.id))["recipe"]["title"] == "Secret Soup"


# --- nutrition ------------------------------------------------------------------------------------

PER_SERVING = {"calories": 520, "protein": 31.5, "carbs": 60, "fat": 12}


def test_claude_saves_a_recipe_with_its_nutrition(ana: User, claude: Claude) -> None:
    saved = claude("create_recipe", recipe=STEW | {"nutrition": PER_SERVING})
    read = claude("get_recipe", id=saved["id"])
    assert read["recipe"] == STEW | {"nutrition": PER_SERVING}
    assert "nutrition_outdated" not in read
    [card] = signed_in_client(ana).get("/api/recipes").json()
    assert card["nutrition"] == PER_SERVING | {"outdated": False}


def test_what_get_recipe_gives_can_be_sent_back(claude: Claude) -> None:
    saved = claude("create_recipe", recipe=STEW | {"nutrition": PER_SERVING})
    read = claude("get_recipe", id=saved["id"])
    change = read["recipe"] | {"servings": 8}
    claude("update_recipe", id=saved["id"], version=1, recipe=change)
    read = claude("get_recipe", id=saved["id"])
    assert read["nutrition_outdated"] is True
    assert read["recipe"]["nutrition"] == PER_SERVING

    claude("update_recipe", id=saved["id"], version=2, recipe=read["recipe"] | {"title": "Chili"})
    assert claude("get_recipe", id=saved["id"])["nutrition_outdated"] is True
    confirmed = read["recipe"] | {"nutrition_confirmed": True}
    claude("update_recipe", id=saved["id"], version=3, recipe=confirmed)
    assert "nutrition_outdated" not in claude("get_recipe", id=saved["id"])


def test_claude_finds_and_fills_in_what_is_missing_and_changes_nothing_else(
    ana: User, claude: Claude
) -> None:
    recipe = make_recipe(ana, "old-stew", photo=("image/jpeg", b"photo"), notes=["Good."])
    make_recipe(ana, "done", nutrition=PER_SERVING)
    outdated = claude("create_recipe", recipe=STEW | {"nutrition": PER_SERVING})
    claude("update_recipe", id=outdated["id"], version=1, recipe=STEW | {"servings": 2})
    browser = signed_in_client(ana)
    before = browser.get(f"/api/recipes/{recipe.address}").json()

    found = claude("search_recipes", needs_nutrition=True)
    assert titles(found) == ["Bean Stew", "Old Stew"]
    assert found["recipes"][0]["nutrition_outdated"] is True
    assert "nutrition" not in found["recipes"][1]
    assert titles(claude("search_recipes", query="old", needs_nutrition=True)) == ["Old Stew"]

    for entry in found["recipes"]:
        version = claude("get_recipe", id=entry["id"])["version"]
        result = claude("set_nutrition", id=entry["id"], version=version, nutrition=PER_SERVING)
        assert result["version"] == version + 1

    assert claude("search_recipes", needs_nutrition=True)["total"] == 0
    after = browser.get(f"/api/recipes/{recipe.address}").json()
    assert after == before | {"nutrition": PER_SERVING | {"outdated": False}}


def test_set_nutrition_is_checked(ana: User, ben: User, claude: Claude) -> None:
    recipe, theirs = make_recipe(ana, "stew"), make_recipe(ben, "theirs")
    of_mine = {"id": str(recipe.id), "nutrition": PER_SERVING}
    assert "Nothing was saved" in claude.fails("set_nutrition", version=2, **of_mine)
    message = claude.fails(
        "set_nutrition", id=str(recipe.id), version=1, nutrition={"calories": 500, "protein": -1}
    )
    assert "nutrition.protein" in message and "nutrition.fat" in message
    assert "nutrition" not in claude("get_recipe", id=str(recipe.id))["recipe"]
    answers = {
        claude.fails("set_nutrition", id=id, version=1, nutrition=PER_SERVING)
        for id in (str(theirs.id), "00000000-0000-4000-8000-000000000000", "nonsense")
    }
    assert len(answers) == 1


# --- the food log ---------------------------------------------------------------------------------

DAY = "2026-12-22"


def test_claude_logs_reads_changes_and_deletes(ana: User, claude: Claude) -> None:
    stew = make_recipe(ana, "stew", nutrition=PER_SERVING)
    from_recipe = claude(
        "add_log_entry", entry={"day": DAY, "recipe_id": str(stew.id), "servings": 1.5}
    )
    assert from_recipe == {
        "id": from_recipe["id"],
        "day": DAY,
        "name": "Stew",
        "servings": 1.5,
        "nutrition": {"calories": 780, "protein": 47.2, "carbs": 90, "fat": 18},
        "recipe_url": f"http://localhost/recipes/{stew.address}",
    }
    snack = claude(
        "add_log_entry", entry={"day": DAY, "name": "Burek", "nutrition": {"calories": 600}}
    )
    assert "servings" not in snack and "recipe_url" not in snack

    targets = {"calories": 2000, "protein": 150, "carbs": None, "fat": None}
    assert claude("set_targets", **targets) == {"calories": 2000, "protein": 150}

    read = claude("get_log", day=DAY)
    assert read["targets"] == {"calories": 2000, "protein": 150}
    [today] = read["days"]
    assert [entry["name"] for entry in today["entries"]] == ["Stew", "Burek"]
    assert today["total"] == {
        "calories": 1380,
        "protein": 47.2,
        "carbs": 90,
        "fat": 18,
        "incomplete": ["protein", "carbs", "fat"],
    }

    changed = claude("update_log_entry", id=from_recipe["id"], change={"servings": 3})
    assert changed["nutrition"]["calories"] == 1560
    claude("update_log_entry", id=snack["id"], change={"day": "2026-12-20", "name": "Cheese burek"})
    read = claude("get_log", day=DAY, days=3)
    assert [len(day["entries"]) for day in read["days"]] == [1, 0, 1]
    assert read["average_of_days_with_entries"]["calories"] == 1080

    assert claude("delete_log_entry", id=snack["id"]) == {"deleted": snack["id"]}
    assert "no log entry with this id" in claude.fails("delete_log_entry", id=snack["id"])
    assert "average_of_days_with_entries" not in claude("get_log", day="2026-12-20")
    # The app has the same log.
    page = signed_in_client(ana).get("/api/log", params={"day": DAY}).json()
    assert [entry["id"] for entry in page["entries"]] == [from_recipe["id"]]


def test_claude_hears_why_something_cant_be_logged(ana, ben, claude: Claude) -> None:
    plain, theirs = make_recipe(ana, "plain"), make_recipe(ben, "theirs", nutrition=PER_SERVING)

    def why(**entry) -> str:
        return claude.fails("add_log_entry", entry={"day": DAY} | entry)

    assert "has no nutrition" in why(recipe_id=str(plain.id), servings=1)
    assert "how many servings" in why(recipe_id=str(plain.id))
    assert "needs a name" in why(name="Burek")
    assert "There is no recipe" in why(recipe_id=str(theirs.id), servings=1)
    assert "At least one of the four" in why(name="Burek", nutrition={})
    # With Claude's own numbers it works without the recipe's.
    mine = {"day": DAY, "recipe_id": str(plain.id), "servings": 1, "nutrition": {"protein": 9}}
    assert claude("add_log_entry", entry=mine)["nutrition"] == {"protein": 9}


def test_the_log_and_targets_are_private_at_the_mcp(web, ana, ben, claude: Claude, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    secret = {"day": DAY, "name": "Secret cake", "nutrition": {"calories": 1234}}
    entry = claude("add_log_entry", entry=secret)
    claude("set_targets", calories=1999, protein=None, carbs=None, fat=None)

    bens = Claude(web, ben)
    read = bens("get_log", day=DAY, days=14)
    assert read["targets"] == {} and all(day["entries"] == [] for day in read["days"])
    missing = "00000000-0000-4000-8000-000000000000"
    for tool, rest in (("update_log_entry", {"change": {"name": "x"}}), ("delete_log_entry", {})):
        assert len({bens.fails(tool, id=id, **rest) for id in (entry["id"], missing, "no")}) == 1
    bens("set_targets", calories=None, protein=80, carbs=None, fat=None)

    claude.fails("add_log_entry", entry=secret | {"servings": 1})
    mine = claude("get_log", day=DAY)
    assert mine["targets"] == {"calories": 1999}
    assert [e["name"] for e in mine["days"][0]["entries"]] == ["Secret cake"]
    assert "Secret cake" not in caplog.text


def test_all_four_targets_must_be_said(web: TestClient, claude: Claude) -> None:
    """So that setting one never drops the others unnoticed."""
    schema = tools_of(web, claude)["set_targets"]["inputSchema"]
    assert set(schema["required"]) == {"calories", "protein", "carbs", "fat"}
    assert "protein" in claude.fails("set_targets", calories=2000)


# --- generated photos -----------------------------------------------------------------------------


def test_photos_are_offered_only_with_a_key(photo_claude: Claude) -> None:
    told = initialize(photo_claude.web, photo_claude)["instructions"]
    assert told == mcp_server.instructions(photos=True)
    assert "only when they asked for it or said yes" in told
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


def test_preferences_are_shared_with_the_app(ana: User, claude: Claude) -> None:
    browser = signed_in_client(ana)
    assert claude("get_preferences") == {"version": 0, "text": ""}
    assert browser.get("/api/preferences").json() == {"text": ""}

    assert claude("update_preferences", version=0, text="- No coriander") == {"version": 1}
    assert browser.get("/api/preferences").json() == {"text": "- No coriander"}

    response = browser.put("/api/preferences", json={"text": "- No coriander\n- More fish"})
    assert response.status_code == 200
    assert claude("get_preferences") == {"version": 2, "text": "- No coriander\n- More fish"}


def test_preferences_with_an_outdated_version_are_not_saved(ana: User, claude: Claude) -> None:
    signed_in_client(ana).put("/api/preferences", json={"text": "From the app"})
    message = claude.fails("update_preferences", version=0, text="From Claude")
    assert "Nothing was saved" in message
    assert "Read them again with get_preferences" in message
    assert claude("get_preferences")["text"] == "From the app"


def test_preferences_are_private_and_limited(web, ana, ben, claude: Claude, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    claude("update_preferences", version=0, text="Only for Ana")
    assert Claude(web, ben)("get_preferences")["text"] == ""
    assert web.get("/api/preferences").status_code == 401
    assert web.put("/api/preferences", json={"text": "x"}).status_code == 401

    browser = signed_in_client(ana)
    for wrong in ("x" * 20_001, "null \x00 character"):
        assert browser.put("/api/preferences", json={"text": wrong}).status_code == 422
        assert "text" in claude.fails("update_preferences", version=1, text=wrong)
    assert claude("get_preferences")["text"] == "Only for Ana"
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


def test_recipes_shared_from_outside_the_household_stay_out(ana, ben, claude: Claude) -> None:
    tart = make_recipe(ben, "tart")
    url = f"/api/recipes/{tart.id}/sharing/people"
    signed_in_client(ben).post(url, json={"email": ana.email})
    assert signed_in_client(ana).get(f"/api/recipes/{tart.address}").status_code == 200

    assert claude("search_recipes")["total"] == 0
    assert "no recipe with this id" in claude.fails("get_recipe", id=str(tart.id))
    message = claude.fails("update_recipe", id=str(tart.id), version=1, recipe=STEW)
    assert "no recipe with this id" in message


def test_claude_cant_change_a_members_recipe_and_hears_why(
    ana, ben, image_model, photo_claude: Claude
) -> None:
    stew = make_recipe(ben, "bean-stew")
    live_together(ana, ben)
    before = signed_in_client(ben).get(f"/api/recipes/{stew.address}").json()

    for message in (
        photo_claude.fails("update_recipe", id=str(stew.id), version=1, recipe=STEW),
        photo_claude.fails("generate_photo", id=str(stew.id)),
    ):
        assert "Nothing was changed: this recipe belongs to ben" in message
        assert f"http://localhost/recipes/{stew.address}" in message
    assert signed_in_client(ben).get(f"/api/recipes/{stew.address}").json() == before
    assert image_model.jobs == []

    # How a try of the owner's stands is only for the owner.
    signed_in_client(ben).post(f"/api/recipes/{stew.id}/image/generate", json={"wish": ""})
    assert photo_claude("get_recipe", id=str(stew.id))["photo"] == "none"


def test_nutrition_in_a_household(web, ana, ben, claude: Claude) -> None:
    make_recipe(ana, "bean-pie")
    values = {"calories": 520, "protein": 31, "carbs": 60, "fat": 12}
    stew = make_recipe(ben, "bean-stew", nutrition=values)
    make_recipe(ben, "bean-dip")
    live_together(ana, ben)

    # Only what the person can fill in themself.
    assert titles(claude("search_recipes", needs_nutrition=True)) == ["Bean Pie"]
    assert claude("get_recipe", id=str(stew.id))["recipe"]["nutrition"] == values
    message = claude.fails("set_nutrition", id=str(stew.id), version=1, nutrition=values)
    assert "Nothing was changed: this recipe belongs to ben" in message

    entry = claude("add_log_entry", entry={"day": DAY, "recipe_id": str(stew.id), "servings": 1})
    assert entry["nutrition"] == values
    theirs = Claude(web, ben)("get_log", day=DAY)
    assert theirs["days"][0]["entries"] == [] and theirs["targets"] == {}


def test_claude_reads_the_members_preferences_and_changes_only_the_persons_own(
    web, ana, ben, claude: Claude
) -> None:
    signed_in_client(ben).put("/api/preferences", json={"text": "- No meat"})
    assert claude("get_preferences") == {"version": 0, "text": ""}
    live_together(ana, ben)

    read = claude("get_preferences")
    assert read == {"version": 0, "text": "", "others": [{"name": "ben", "text": "- No meat"}]}
    claude("update_preferences", version=0, text="- More fish")

    bens = Claude(web, ben)("get_preferences")
    assert (bens["text"], bens["version"]) == ("- No meat", 1)
    assert bens["others"] == [{"name": "ana", "text": "- More fish"}]
    # The app shows each person only their own.
    assert signed_in_client(ana).get("/api/preferences").json() == {"text": "- More fish"}

    move_out(ben, removed_by=ana)
    assert claude("get_preferences") == {"version": 1, "text": "- More fish"}
    assert Claude(web, ben)("get_preferences") == {"version": 1, "text": "- No meat"}


# --- the pantry -----------------------------------------------------------------------------------


def pantry_of(claude: Claude) -> dict[str, tuple]:
    items = claude("get_pantry")["items"]
    return {each["name"]: (each["state"], each["place"], each.get("note")) for each in items}


def test_claude_adds_changes_and_removes_several_items_in_one_call(ana, claude: Claude) -> None:
    assert claude("get_pantry") == {"items": []}
    egg = {"name": "egg", "place": "fridge", "note": "6 left"}
    rice, stew = ({"name": n, "place": "cupboard"} for n in ("rice", "leftover stew"))
    added = claude("update_pantry", set=[egg, rice, stew, {"name": "Salt", "place": "cupboard"}])
    assert added == {"added": ["egg", "rice", "leftover stew", "salt"]}

    today = datetime.now(UTC).date().isoformat()
    assert claude(
        "update_pantry",
        set=[
            {"name": "egg", "state": "low", "note": ""},
            {"name": "saffron", "state": "out"},
            {"name": "leek", "place": "fridge"},
        ],
        remove=["leftover stew", "sugar"],
    ) == {
        "added": ["leek"],
        "changed": [{"name": "egg", "state": "low", "place": "fridge", "changed": today}],
        "removed": ["leftover stew"],
        "not_found": ["sugar", "saffron"],
    }
    assert pantry_of(claude) == {
        "egg": ("low", "fridge", None),
        "leek": ("in stock", "fridge", None),
        "rice": ("in stock", "cupboard", None),
        "salt": ("in stock", "cupboard", None),
    }
    # The app has the same.
    shown = signed_in_client(ana).get("/api/pantry").json()["items"]
    assert [each["name"] for each in shown] == ["egg", "leek", "rice", "salt"]


def test_claude_uses_the_pantry_of_the_household_its_person_is_in(
    web, ana, ben, claude: Claude
) -> None:
    bens = Claude(web, ben)
    claude("update_pantry", set=[{"name": "rice", "place": "cupboard"}])
    assert pantry_of(bens) == {}
    assert bens("update_pantry", remove=["rice"]) == {"not_found": ["rice"]}

    live_together(ana, ben)
    bens("update_pantry", set=[{"name": "rice", "state": "out"}])
    assert pantry_of(claude) == pantry_of(bens) == {"rice": ("out", "cupboard", None)}

    move_out(ben)
    assert pantry_of(bens) == {}
    assert bens("update_pantry", set=[{"name": "rice", "state": "low"}]) == {"not_found": ["rice"]}
    assert pantry_of(claude) == {"rice": ("out", "cupboard", None)}


def test_a_pantry_change_that_is_refused_changes_nothing(claude: Claude, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    good = {"name": "truffle", "place": "fridge"}
    twice = claude.fails("update_pantry", set=[good, {"name": "Truffle", "state": "low"}])
    assert "Nothing was changed. Name each item only once." in twice
    assert "note" in claude.fails("update_pantry", set=[good | {"note": "x" * 101}])
    assert "place" in claude.fails("update_pantry", set=[good | {"place": "garage"}])
    many = [{"name": f"item {n}", "place": "cupboard"} for n in range(300)]
    claude("update_pantry", set=many)
    assert "at most 300 items" in claude.fails("update_pantry", set=[good])
    assert len(pantry_of(claude)) == 300
    assert "truffle" not in caplog.text and "item 7" not in caplog.text


def test_the_fullest_pantry_fits_in_what_claude_takes(claude: Claude) -> None:
    many = [
        {"name": f"{n:03}" + "n" * 97, "place": "cupboard", "note": "x" * 100} for n in range(300)
    ]
    claude("update_pantry", set=many)
    # Claude Code takes 25,000 tokens; a token is 3 characters or more in such text.
    assert len(claude._call("get_pantry", {})[1]) < 90_000


# --- the meal plan --------------------------------------------------------------------------------

MONDAY, TUESDAY, SUNDAY = "2026-12-21", "2026-12-22", "2026-12-27"
VALUES = {"calories": 520, "protein": 31.5, "carbs": 60, "fat": 4.2}


def plan_of(claude: Claude, first: str = MONDAY, last: str = SUNDAY) -> dict[str, list[dict]]:
    """The days that have meals."""
    days = claude("get_meal_plan", first=first, last=last)["days"]
    return {each["day"]: each["meals"] for each in days if each["meals"]}


def test_claude_plans_and_changes_a_week_in_single_calls(ana: User, claude: Claude) -> None:
    stew = make_recipe(ana, "stew", nutrition=VALUES)
    empty = claude("get_meal_plan", first=MONDAY, last=SUNDAY)["days"]
    assert [(day["day"][-2:], day["meals"]) for day in empty] == [
        (str(day), []) for day in range(21, 28)
    ]

    answer = claude(
        "update_meal_plan",
        add=[
            {"day": MONDAY, "label": "dinner", "recipe_id": str(stew.id), "servings": 6},
            {"day": TUESDAY, "label": "lunch", "recipe_id": str(stew.id), "leftovers": True},
            {"day": TUESDAY, "label": "dinner", "text": "Fish cakes"},
            {"day": SUNDAY, "text": "Picnic"},
        ],
    )
    assert set(answer) == {"added"}
    cooked, again, cakes, picnic = (meal["id"] for meal in answer["added"])
    recipe = {
        "title": "Stew",
        "recipe_id": str(stew.id),
        "recipe_url": f"http://localhost/recipes/{stew.address}",
        "nutrition_per_serving": VALUES,
    }
    assert plan_of(claude) == {
        MONDAY: [{"id": cooked, "label": "dinner", "servings": 6, **recipe}],
        TUESDAY: [
            {"id": again, "label": "lunch", "leftovers": True, **recipe},
            {"id": cakes, "label": "dinner", "title": "Fish cakes"},
        ],
        SUNDAY: [{"id": picnic, "title": "Picnic"}],
    }

    gone = str(uuid.uuid4())
    changed = claude(
        "update_meal_plan",
        add=[{"day": TUESDAY, "label": "dinner", "text": "Eating out"}],
        change=[{"id": cakes, "day": "2026-12-24"}, {"id": gone, "text": "Pie"}],
        remove=[picnic],
    )
    assert [(meal["title"], meal["day"]) for meal in changed["added"]] == [("Eating out", TUESDAY)]
    moved = {"id": cakes, "day": "2026-12-24", "label": "dinner", "title": "Fish cakes"}
    assert changed["changed"] == [moved]
    assert changed["removed"] == [{"id": picnic, "day": SUNDAY, "title": "Picnic"}]
    assert changed["not_found"] == [gone]
    assert {day: [meal["title"] for meal in meals] for day, meals in plan_of(claude).items()} == {
        MONDAY: ["Stew"],
        TUESDAY: ["Stew", "Eating out"],
        "2026-12-24": ["Fish cakes"],
    }


def test_claude_uses_the_plan_of_the_household_its_person_is_in(
    web: TestClient, ana: User, ben: User, claude: Claude
) -> None:
    bens = Claude(web, ben)
    [soup] = claude("update_meal_plan", add=[{"day": MONDAY, "text": "Soup"}])["added"]
    assert plan_of(bens) == {}
    assert bens("update_meal_plan", remove=[soup["id"]]) == {"not_found": [soup["id"]]}

    live_together(ana, ben)
    bens("update_meal_plan", change=[{"id": soup["id"], "text": "Leek soup"}])
    assert plan_of(claude) == plan_of(bens) == {MONDAY: [{"id": soup["id"], "title": "Leek soup"}]}

    move_out(ben)
    assert plan_of(bens) == {}
    change = [{"id": soup["id"], "text": "Mine"}]
    assert bens("update_meal_plan", change=change) == {"not_found": [soup["id"]]}
    assert plan_of(claude)[MONDAY][0]["title"] == "Leek soup"


def test_claude_logs_a_planned_meal_for_its_person_only(
    web: TestClient, ana: User, ben: User, claude: Claude
) -> None:
    live_together(ana, ben)
    stew = make_recipe(ben, "stew", nutrition=VALUES)
    claude("update_meal_plan", add=[{"day": MONDAY, "recipe_id": str(stew.id)}])
    before = plan_of(claude)
    [meal] = before[MONDAY]
    entry = {"day": MONDAY, "recipe_id": meal["recipe_id"], "servings": 1.5}
    assert claude("add_log_entry", entry=entry)["nutrition"]["calories"] == 780
    bens = Claude(web, ben)
    assert bens("get_log", day=MONDAY)["days"][0]["entries"] == []
    assert plan_of(bens) == plan_of(claude) == before


def test_a_meal_whose_recipe_is_gone_says_so_to_claude(ana: User, claude: Claude) -> None:
    stew = make_recipe(ana, "stew", nutrition=VALUES)
    claude("update_meal_plan", add=[{"day": MONDAY, "recipe_id": str(stew.id), "servings": 3}])
    signed_in_client(ana).delete(f"/api/recipes/{stew.id}")
    [meal] = plan_of(claude)[MONDAY]
    del meal["id"]
    assert meal == {"title": "Stew", "recipe_unavailable": True, "servings": 3}


def test_a_plan_change_that_is_refused_changes_nothing(
    ana: User, ben: User, claude: Claude, caplog
) -> None:
    caplog.set_level(logging.DEBUG)
    good = {"day": MONDAY, "text": "Truffle toast"}
    theirs = make_recipe(ben, "pie")
    signed_in_client(ben).post(
        f"/api/recipes/{theirs.id}/sharing/people", json={"email": ana.email}
    )
    refused = claude.fails(
        "update_meal_plan", add=[good, {"day": MONDAY, "recipe_id": str(theirs.id)}]
    )
    assert str(theirs.id) in refused and "save a copy" in refused
    some_id = str(uuid.uuid4())
    twice = claude.fails("update_meal_plan", add=[good], change=[{"id": some_id}], remove=[some_id])
    assert "Nothing was changed. Name each meal only once." in twice
    assert "a recipe or a text" in claude.fails("update_meal_plan", add=[good, {"day": MONDAY}])
    many = [good] * 11
    assert "at most 10 meals" in claude.fails("update_meal_plan", add=many)
    assert "At most 14 days" in claude.fails("get_meal_plan", first=MONDAY, last="2027-01-04")
    assert "before the first" in claude.fails("get_meal_plan", first=SUNDAY, last=MONDAY)
    assert plan_of(claude) == {}
    assert "Truffle" not in caplog.text


def test_the_fullest_plan_fits_in_what_claude_takes(ana: User, claude: Claude) -> None:
    recipe = make_recipe(ana, "long", title="long title " * 18 + "ab", nutrition=VALUES)
    meal = {"recipe_id": str(recipe.id), "label": "breakfast", "servings": 100}
    days = [f"2026-12-{day}" for day in range(10, 24)]
    claude("update_meal_plan", add=[meal | {"day": day} for day in days for _ in range(10)])
    text = claude._call("get_meal_plan", {"first": days[0], "last": days[-1]})[1]
    assert text.count("breakfast") == 140
    # Claude Code takes 25,000 tokens; a token is 3 characters or more in such text.
    assert len(text) < 90_000


# --- the shopping list ----------------------------------------------------------------------------


def list_of(claude: Claude, today: str = MONDAY) -> dict[str, tuple]:
    sections = claude("get_shopping_list", today=today)["sections"]
    return {
        each["name"]: (section, each.get("amount"), each.get("note"), each.get("ticked", False))
        for section, items in sections.items()
        for each in items
    }


def test_claude_changes_several_items_in_one_call(ana: User, claude: Claude) -> None:
    assert claude("get_shopping_list", today=MONDAY) == {"sections": {}}
    added = claude(
        "update_shopping_list",
        add=[
            {"name": "Egg", "amount": 6, "unit": "piece", "note": "free range"},
            {"name": "gift wrap", "section": "household"},
            {"name": "leek"},
            {"name": "oat"},
        ],
    )
    assert added == {
        "added": [
            {"name": "egg", "amount": "6 piece", "note": "free range"},
            {"name": "gift wrap"},
            {"name": "leek"},
            {"name": "oat"},
        ]
    }
    changed = claude(
        "update_shopping_list",
        add=[{"name": "egg", "amount": 4, "unit": "piece"}],
        change=[
            {
                "name": "leek",
                "amounts": [{"amount": 200, "unit": "g"}, {"amount": 1, "unit": "piece"}],
            },
            {"name": "saffron", "note": "x"},
        ],
        tick=["gift wrap"],
        remove=["oat", "sugar"],
    )
    assert changed == {
        "changed": [
            {"name": "egg", "amount": "10 piece", "note": "free range"},
            {"name": "leek", "amount": "200 g + 1 piece"},
            {"name": "gift wrap", "ticked": True},
        ],
        "removed": ["oat"],
        "not_found": ["sugar", "saffron"],
    }
    assert list_of(claude) == {
        "leek": ("produce", "200 g + 1 piece", None, False),
        "egg": ("dairy and eggs", "10 piece", "free range", False),
        "gift wrap": ("household", None, None, True),
    }
    shown = signed_in_client(ana).get("/api/shopping").json()["items"]
    assert [each["name"] for each in shown] == ["leek", "egg", "gift wrap"]


def test_claude_adds_planned_days_follows_the_plan_and_finishes(ana, claude: Claude) -> None:
    lines = [
        {"item": "leek", "amount": 2, "unit": "piece"},
        {"item": "rice", "amount": 100, "unit": "g"},
        {"item": "chive", "optional": True},
        {"item": "bean", "amount": 1, "unit": "can"},
    ]
    stew = make_recipe(ana, "stew", ingredients=lines)
    claude("update_pantry", set=[{"name": "rice", "place": "cupboard"}])
    [meal, _] = claude(
        "update_meal_plan",
        add=[
            {"day": MONDAY, "recipe_id": str(stew.id), "servings": 4},
            {"day": TUESDAY, "text": "Picnic"},
        ],
    )["added"]

    days = {"first": MONDAY, "last": SUNDAY}
    stew_on_monday, picnic = {"day": MONDAY, "title": "Stew"}, {"day": TUESDAY, "title": "Picnic"}
    assert claude("get_planned_needs", **days) == {
        "meals": [stew_on_monday],
        "needed": [{"name": "bean", "amount": "2 can"}, {"name": "leek", "amount": "4 piece"}],
        "at_home": [{"name": "rice", "amount": "200 g"}],
        "optional": [{"name": "chive"}],
        "ingredients_unknown": [picnic],
    }
    assert list_of(claude) == {}
    assert claude("add_planned_days", **days, take=["Chive"], leave=["bean"]) == {
        "meals": [stew_on_monday],
        "added": [{"name": "leek", "amount": "4 piece"}, {"name": "chive"}],
        "left_out": [{"name": "rice", "amount": "200 g"}, {"name": "bean", "amount": "2 can"}],
        "ingredients_unknown": [picnic],
    }
    again = claude("add_planned_days", **days, take=["rice"])
    assert again == {"already_on_the_list": [stew_on_monday], "ingredients_unknown": [picnic]}

    claude("update_meal_plan", change=[{"id": meal["id"], "servings": 5}])
    change = {
        "title": "Stew",
        "day": MONDAY,
        "change": "changed",
        "more": [{"name": "leek", "amount": "1 piece"}, {"name": "bean", "amount": "0.5 can"}],
        "left_out": [{"name": "rice", "amount": "50 g"}],
    }
    assert claude("get_shopping_list", today=MONDAY)["plan_changes"] == [change]
    assert claude("follow_meal_plan", today=MONDAY) == {"plan_changes": [change]}
    assert claude("follow_meal_plan", today=MONDAY) == {"plan_changes": []}

    claude("update_shopping_list", add=[{"name": "dish soap"}], tick=["dish soap", "leek"])
    refused = claude.fails("finish_shopping")
    assert "Nothing was changed" in refused and "dish soap, leek" in refused
    assert claude(
        "finish_shopping",
        bought=["leek", "dish soap", "chive", "jam"],
        places=[
            {"name": "leek", "place": "fridge"},
            {"name": "Dish soap", "place": "none"},
            {"name": "chive", "place": "fridge"},
        ],
    ) == {
        "in_pantry": ["leek", "chive"],
        "not_in_pantry": ["dish soap"],
        "not_found": ["jam"],
    }
    assert set(list_of(claude)) == {"bean"}
    assert pantry_of(claude)["leek"] == ("in stock", "fridge", None)
    claude("update_shopping_list", add=[{"name": "dish soap"}], tick=["dish soap"])
    assert claude("finish_shopping") == {"not_in_pantry": ["dish soap"]}


def test_claude_uses_the_list_of_the_household_its_person_is_in(
    web: TestClient, ana: User, ben: User, claude: Claude
) -> None:
    bens = Claude(web, ben)
    claude("update_pantry", set=[{"name": "rice", "place": "cupboard", "state": "low"}])
    assert list_of(bens) == {}
    assert bens("update_shopping_list", remove=["rice"]) == {"not_found": ["rice"]}
    live_together(ana, ben)
    bens("update_shopping_list", change=[{"name": "rice", "note": "brown"}])
    assert list_of(claude) == list_of(bens)
    assert list_of(claude)["rice"][2] == "brown"
    move_out(ben)
    assert list_of(bens) == {}
    assert bens("finish_shopping", bought=["rice"]) == {"not_found": ["rice"]}
    assert set(list_of(claude)) == {"rice"}


def test_a_list_change_that_is_refused_changes_nothing(claude: Claude, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    good = {"name": "truffle"}
    twice = claude.fails("update_shopping_list", add=[good], remove=["Truffle"])
    assert "Nothing was changed. Say only one thing about each item." in twice
    assert "unit" in claude.fails("update_shopping_list", add=[good | {"amount": 2}])
    assert "section" in claude.fails("update_shopping_list", add=[good | {"section": "attic"}])
    backwards = {"first": SUNDAY, "last": MONDAY}
    assert "before the first" in claude.fails("get_planned_needs", **backwards)
    assert "At most 14 days" in claude.fails("add_planned_days", first=MONDAY, last="2027-01-04")
    many = [{"name": f"item {n}"} for n in range(300)]
    claude("update_shopping_list", add=many)
    assert "at most 300 items" in claude.fails("update_shopping_list", add=[good])
    pantry = [{"name": "truffle", "place": "fridge", "state": "low"}]
    assert "at most 300 items" in claude.fails("update_pantry", set=pantry)
    assert len(list_of(claude)) == 300 and pantry_of(claude) == {}
    assert "truffle" not in caplog.text and "item 7" not in caplog.text


def test_the_fullest_list_fits_in_what_claude_takes(claude: Claude) -> None:
    many = [
        {"name": f"{n:03}" + "n" * 97, "amount": 1000, "unit": "piece", "note": "x" * 100}
        for n in range(300)
    ]
    claude("update_shopping_list", add=many, tick=[each["name"] for each in many])
    # Claude Code takes 25,000 tokens; a token is 3 characters or more in such text.
    assert len(claude._call("get_shopping_list", {"today": MONDAY})[1]) < 90_000
