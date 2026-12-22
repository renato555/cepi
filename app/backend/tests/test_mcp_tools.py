"""The MCP's tools, called over HTTP with a connected app's token."""

import json
import logging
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


def test_these_are_all_the_tools_and_none_deletes(web: TestClient, claude: Claude) -> None:
    tools = tools_of(web, claude)
    assert set(tools) == {
        "search_recipes",
        "get_recipe",
        "create_recipe",
        "update_recipe",
        "get_preferences",
        "update_preferences",
    }
    read_only = {name for name, tool in tools.items() if tool["annotations"]["readOnlyHint"]}
    assert read_only == {"search_recipes", "get_recipe", "get_preferences"}

    # How to write a recipe comes from the one definition of it.
    content = tools["create_recipe"]["inputSchema"]["$defs"]
    assert "title case" in content["RecipeContent"]["properties"]["title"]["description"]
    assert "lowercase singular" in content["NewIngredientLine"]["properties"]["item"]["description"]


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
