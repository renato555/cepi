"""The shopping list through the API: by hand, from the plan and recipes, the pantry, buying, and
joining and leaving."""

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as StillWaiting

import pytest
from fastapi.testclient import TestClient
from helpers import (
    TODAY,
    at_once,
    live_together,
    make_recipe,
    make_user,
    move_out,
    signed_in_client,
)
from sqlalchemy import func, select, update

from cepi_api import db, households, shopping_items
from cepi_api.main import app
from cepi_api.models import (
    Household,
    Recipe,
    RemovedShoppingItem,
    ShoppingItem,
    ShoppingMeal,
    User,
)
from cepi_api.sections import section_of
from cepi_api.shopping_items import shown

URL = "/api/shopping"
MONDAY, TUESDAY, FRIDAY = "2026-12-21", "2026-12-22", "2026-12-25"


@pytest.fixture
def cleo() -> User:
    return make_user("cleo@example.com")


def ok(response) -> dict | list:
    assert response.status_code == 200, response.text
    return response.json()


def change(user: User, **changes) -> dict:
    return ok(signed_in_client(user).patch(URL, json=changes))


def new(name: str, amount: float | None = None, unit: str | None = None, **more) -> dict:
    return {"name": name, **({"amount": amount, "unit": unit} if amount else {}), **more}


def write(amounts: list[dict]) -> str:
    """[{"amount": 200, "unit": "g"}] → "200 g"."""
    return " + ".join(f"{each['amount']:g} {each['unit']}" for each in amounts)


def full(user: User) -> dict[str, dict]:
    items = ok(signed_in_client(user).get(URL))["items"]
    return {each["name"]: each for each in items}


def listed(user: User) -> dict[str, str]:
    """Each item's amount; ticked ones have a ✓."""
    return {
        name: write(each["amounts"]) + (" ✓" if each["ticked"] else "")
        for name, each in full(user).items()
    }


def tick(user: User, *names: str, ticked: bool = True) -> dict:
    items = full(user)
    ticks = [
        {"id": items[n]["id"], "version": items[n]["version"], "ticked": ticked} for n in names
    ]
    return ok(signed_in_client(user).post(f"{URL}/ticks", json={"ticks": ticks}))


def pantry(user: User, *items: dict, remove: tuple[str, ...] = ()) -> None:
    body = {"set": items, "remove": remove}
    ok(signed_in_client(user).patch("/api/pantry", json=body))


def at_home(name: str, state: str = "in stock", place: str = "cupboard") -> dict:
    return {"name": name, "state": state, "place": place}


def pantry_of(user: User) -> dict[str, tuple[str, str]]:
    items = ok(signed_in_client(user).get("/api/pantry"))["items"]
    return {each["name"]: (each["state"], each["place"]) for each in items}


def line(item: str, amount: float | None = None, unit: str | None = None, **more) -> dict:
    return {"item": item, "amount": amount, "unit": unit, **more}


def plan(user: User, day: str, recipe: Recipe | None = None, **more) -> str:
    """Adds a meal; returns its id."""
    meal = {"day": day, **({"recipe_id": str(recipe.id)} if recipe else {}), **more}
    [added] = ok(signed_in_client(user).patch("/api/plan", json={"add": [meal]}))["added"]
    return added["id"]


def change_meal(user: User, id: str, **more) -> None:
    ok(signed_in_client(user).patch("/api/plan", json={"change": [{"id": id, **more}]}))


def remove_meal(user: User, id: str) -> None:
    ok(signed_in_client(user).patch("/api/plan", json={"remove": [id]}))


def needs(user: User, *days: str) -> dict:
    return ok(signed_in_client(user).get(f"{URL}/planned", params={"day": days}))


def add_days(user: User, *days: str, **picks) -> None:
    ok(signed_in_client(user).post(f"{URL}/planned", json={"days": days, **picks}))


def plan_changes(user: User, today: str = MONDAY) -> list[tuple]:
    def items(all: list[dict]) -> dict[str, str]:
        return {each["name"]: write(each["amounts"]) for each in all}

    changes = ok(signed_in_client(user).get(f"{URL}/plan-changes", params={"today": today}))
    return [
        (
            c["title"],
            c["day"],
            c["change"],
            items(c["more"]),
            items(c["less"]),
            items(c["left_out"]),
        )
        for c in changes
    ]


def follow(user: User, today: str = MONDAY) -> None:
    ok(signed_in_client(user).post(f"{URL}/plan-changes", json={"today": today}))


def finish(user: User, **places: str) -> dict:
    """Done shopping, with everything that is ticked; `dish_soap="none"` for what is new."""
    items = [
        {"id": each["id"], "place": places.get(name.replace(" ", "_"))}
        for name, each in full(user).items()
        if each["ticked"]
    ]
    return ok(signed_in_client(user).post(f"{URL}/finish", json={"items": items}))


def set_lines(recipe: Recipe, owner: User, lines: list[dict], servings: int = 2) -> None:
    body = {
        "title": recipe.title,
        "description": "",
        "servings": servings,
        "prep_minutes": 1,
        "cook_minutes": 1,
        "ingredients": lines,
        "instructions": ["Cook."],
        "notes": [],
    }
    ok(signed_in_client(owner).put(f"/api/recipes/{recipe.id}", json=body))


def stored(model=ShoppingItem) -> int:
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(model)) or 0


# --- by hand --------------------------------------------------------------------------------------


def test_adding_changing_and_removing(ana: User) -> None:
    assert listed(ana) == {}
    change(ana, add=[new("Dish  Soap", note="lemon"), new("egg", 6, "piece")])
    assert listed(ana) == {"egg": "6 piece", "dish soap": ""}
    assert full(ana)["dish soap"]["note"] == "lemon"

    change(ana, change=[{"name": "egg", "amounts": [{"amount": 10, "unit": "piece"}]}])
    change(ana, change=[{"name": "egg", "note": "free range"}])
    egg = full(ana)["egg"]
    assert (write(egg["amounts"]), egg["note"]) == ("10 piece", "free range")
    change(ana, change=[{"name": "egg", "amounts": [], "note": ""}])
    assert (listed(ana)["egg"], full(ana)["egg"]["note"]) == ("", "")

    answer = change(ana, remove=["egg"], change=[{"name": "leek", "note": "x"}])
    assert [each["name"] for each in answer["items"]] == ["dish soap"]
    assert [each["name"] for each in answer["removed"]] == ["egg"]
    assert answer["not_found"] == ["leek"]


def test_amounts_add_up_by_unit(ana: User) -> None:
    change(ana, add=[new("tomato", 200, "g")])
    change(ana, add=[new("tomato", 1, "piece"), new("tomato", 50.5, "g")])
    assert listed(ana) == {"tomato": "251 g + 1 piece"}
    change(ana, add=[new("tomato", note="ripe")])
    assert listed(ana) == {"tomato": "251 g + 1 piece"}
    amounts = [{"amount": 3, "unit": "piece"}, {"amount": 1, "unit": "can"}]
    change(ana, change=[{"name": "tomato", "amounts": amounts}])
    assert listed(ana) == {"tomato": "3 piece + 1 can"}


@pytest.mark.parametrize(
    ("amount", "unit", "read"),
    [
        (0.2, "g", 1),
        (133.4, "g", 134),
        (300.000001, "g", 300),
        (0.333333, "cup", 0.333),
        (0.999999, "can", 1),
        (2.4, "piece", 2.5),
        (0.05, "tsp", 0.25),
        (3, "piece", 3),
    ],
)
def test_amounts_are_shown_rounded_up(amount: float, unit: str, read: float) -> None:
    assert shown(amount, unit) == read


def test_a_removal_can_be_undone_for_a_while(ana: User, ben: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece")])
    plan(ana, TUESDAY, stew)
    add_days(ana, TUESDAY)
    change(ana, add=[new("leek", 100, "g", note="thin"), new("egg")])
    before = full(ana)["leek"]
    [removed] = change(ana, remove=["leek"])["removed"]
    url = f"{URL}/removed/{removed['id']}/restore"
    assert signed_in_client(ben).post(url).status_code == 422
    assert ok(signed_in_client(ana).post(url))["items"][0] == before
    ok(signed_in_client(ana).post(url))
    assert full(ana)["leek"] == before

    # Added again in the meantime: both count.
    change(ana, remove=["leek"])
    change(ana, add=[new("leek", 1, "piece")])
    ok(signed_in_client(ana).post(url))
    assert listed(ana)["leek"] == "100 g + 3 piece"

    [removed] = change(ana, remove=["egg"])["removed"]
    with db.new_session() as s:
        s.execute(update(RemovedShoppingItem).values(removed_at="2026-01-01T00:00:00Z"))
        s.commit()
    change(ana, remove=["leek"])
    assert stored(RemovedShoppingItem) == 1
    gone = signed_in_client(ana).post(f"{URL}/removed/{removed['id']}/restore")
    assert gone.status_code == 422 and "Add it again" in gone.json()["detail"]


@pytest.mark.parametrize(
    "body",
    [
        {"add": [new("  ")]},
        {"add": [new("x" * 101)]},
        {"add": [new("nul\x00")]},
        {"add": [new("egg", note="x" * 101)]},
        {"add": [{"name": "egg", "amount": 2}]},
        {"add": [{"name": "egg", "unit": "piece"}]},
        {"add": [new("egg", 2, "kg")]},
        {"add": [new("egg", -2, "piece")]},
        {"add": [new("egg", section="garden")]},
        {"add": [new("Rice")], "remove": ["rice"]},
        {"tick": ["rice"], "untick": ["rice"]},
        {"change": [{"name": "rice"}, {"name": "Rice"}]},
        {"change": [{"name": "rice", "amounts": [{"amount": 1, "unit": "g"}] * 2}]},
    ],
)
def test_a_change_with_something_wrong_changes_nothing(ana: User, body: dict) -> None:
    change(ana, add=[new("rice")])
    body = {**body, "add": [new("salt"), *body.get("add", [])]}
    assert signed_in_client(ana).patch(URL, json=body).status_code == 422
    assert listed(ana) == {"rice": ""}


def test_a_list_has_a_limit(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shopping_items, "MAX_ITEMS", 3)
    pie = make_recipe(ana, "pie", ingredients=[line("leek"), line("flour")])
    plan(ana, TUESDAY, pie)
    pantry(ana, at_home("milk"))
    change(ana, add=[new("a"), new("b"), new("c")])
    client = signed_in_client(ana)
    for response in (
        client.patch(URL, json={"add": [new("d")]}),
        client.post(f"{URL}/planned", json={"days": [TUESDAY]}),
        client.post(f"{URL}/recipes/{pie.id}", json={"servings": 2}),
        client.patch("/api/pantry", json={"set": [at_home("milk", "low")]}),
    ):
        assert response.status_code == 422
        assert "at most 3 items" in response.json()["detail"]
    assert set(listed(ana)) == {"a", "b", "c"}
    assert pantry_of(ana) == {"milk": ("in stock", "cupboard")}
    change(ana, add=[new("a", 1, "g"), new("d")], remove=["b"])
    assert set(listed(ana)) == {"a", "c", "d"}


# --- sections -------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "section"),
    [
        ("leek", "produce"),
        ("red onion", "produce"),
        ("cherry tomatoes", "produce"),
        ("chicken breast", "meat and fish"),
        ("ground beef", "meat and fish"),
        ("greek yogurt", "dairy and eggs"),
        ("onion powder", "oils, sauces and spices"),
        ("dried basil", "oils, sauces and spices"),
        ("canned tuna", "tins and jars"),
        ("coconut milk", "tins and jars"),
        ("frozen pea", "frozen"),
        ("dish soap", "household"),
        ("birthday card", "other"),
    ],
)
def test_common_items_have_a_section(name: str, section: str) -> None:
    assert section_of(name) == section


def test_items_come_by_section_and_a_changed_one_is_kept(ana: User, ben: User) -> None:
    change(ana, add=[new("gift wrap"), new("milk"), new("leek"), new("apple")])
    assert list(full(ana)) == ["apple", "leek", "milk", "gift wrap"]
    change(ana, change=[{"name": "gift wrap", "section": "household"}])
    change(ana, add=[new("tealight", section="household")])
    change(ana, remove=["gift wrap", "tealight"])
    live_together(ana, ben)
    change(ben, add=[new("gift wrap"), new("tealight")])
    sections = {name: each["section"] for name, each in full(ben).items()}
    assert sections["gift wrap"] == sections["tealight"] == "household"
    suggested = ok(signed_in_client(ben).get(f"{URL}/suggestions"))
    assert suggested == ["gift wrap", "tealight"]


# --- from the plan --------------------------------------------------------------------------------


def test_planned_days_are_scaled_and_added_up(ana: User, ben: User) -> None:
    live_together(ana, ben)
    stew = make_recipe(
        ana,
        "stew",
        ingredients=[
            line("potato", 300, "g", amount_max=400),
            line("carrot", 1, "piece"),
            line("rice", 100, "g"),
            {"group": "To serve", "items": [line("salt"), line("parsley", optional=True)]},
        ],
    )
    pie = make_recipe(
        ben, "pie", ingredients=[line("Potato", 200, "g"), line("carrot", 50, "g"), line("salt")]
    )
    plan(ana, MONDAY, stew, servings=4)
    plan(ana, TUESDAY, stew, leftovers=True)
    plan(ana, TUESDAY, pie, servings=3)
    plan(ana, TUESDAY, text="Eating out")
    plan(ana, FRIDAY, pie, servings=2)
    pantry(ben, at_home("rice"), at_home("carrot", "low"))

    preview = needs(ana, MONDAY, TUESDAY)
    assert [(m["day"], m["title"]) for m in preview["meals"]] == [
        (MONDAY, "Stew"),
        (TUESDAY, "Pie"),
    ]
    assert preview["unknown"] == [
        {"day": TUESDAY, "title": "Eating out", "recipe_unavailable": False}
    ]
    assert preview["covered"] == []
    assert [
        (n["name"], write(n["amounts"]), n["optional"], n["in_stock"], n["meals"])
        for n in preview["needs"]
    ] == [
        ("carrot", "75 g + 2 piece", False, False, ["Stew", "Pie"]),
        ("parsley", "", True, False, ["Stew"]),
        ("potato", "1100 g", False, False, ["Stew", "Pie"]),
        ("rice", "200 g", False, True, ["Stew"]),
        ("salt", "", False, False, ["Stew", "Pie"]),
    ]
    assert listed(ana) == {"carrot": ""}  # low; looking adds nothing

    add_days(ana, MONDAY, TUESDAY)
    expected = {"carrot": "75 g + 2 piece", "potato": "1100 g", "salt": ""}
    assert listed(ana) == listed(ben) == expected


def test_what_is_at_home_or_optional_is_added_only_when_selected(ana: User) -> None:
    lines = [
        line("rice", 100, "g"),
        line("chive", 1, "bunch", optional=True),
        line("leek", 1, "piece"),
        line("leek", 1, "piece", optional=True),
        line("oil", 1, "tbsp"),
    ]
    bowl = make_recipe(ana, "bowl", ingredients=lines)
    pantry(ana, at_home("rice"), at_home("oil"))
    plan(ana, MONDAY, bowl)
    plan(ana, TUESDAY, bowl)
    add_days(ana, MONDAY)
    assert listed(ana) == {"leek": "1 piece"}
    take = [{"name": "rice"}, {"name": "chive", "optional": True}]
    add_days(ana, TUESDAY, take=take, leave=[{"name": "leek"}])
    assert listed(ana) == {"chive": "1 bunch", "leek": "1 piece", "rice": "100 g"}


def test_adding_the_same_days_again_changes_nothing(ana: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece"), line("salt")])
    plan(ana, MONDAY, stew)
    add_days(ana, MONDAY)
    change(ana, remove=["salt"])
    before = full(ana)
    add_days(ana, MONDAY, TUESDAY, take=[{"name": "salt"}])
    assert full(ana) == before
    preview = needs(ana, MONDAY)
    assert (preview["meals"], preview["needs"]) == ([], [])
    assert preview["covered"] == [{"day": MONDAY, "title": "Stew"}]
    assert plan_changes(ana) == []

    # Also not after everything was bought.
    tick(ana, "leek")
    finish(ana, leek="fridge")
    add_days(ana, MONDAY)
    assert listed(ana) == {}


def test_a_changed_meal_is_reported_and_updated(ana: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece"), line("bean", 100, "g")])
    pie = make_recipe(ana, "pie", ingredients=[line("leek", 1, "piece"), line("flour", 50, "g")])
    id = plan(ana, TUESDAY, stew, servings=2)
    add_days(ana, TUESDAY)
    change(ana, add=[new("bean", 30, "g")])

    change_meal(ana, id, servings=4)
    more = ("Stew", TUESDAY, "changed", {"leek": "2 piece", "bean": "100 g"}, {}, {})
    assert plan_changes(ana) == [more]
    assert listed(ana) == {"leek": "2 piece", "bean": "130 g"}  # never by itself
    follow(ana)
    assert listed(ana) == {"leek": "4 piece", "bean": "230 g"}
    assert plan_changes(ana) == []

    change_meal(ana, id, recipe_id=str(pie.id), servings=2, day=FRIDAY)
    assert plan_changes(ana) == [
        ("Pie", FRIDAY, "changed", {"flour": "50 g"}, {"leek": "3 piece", "bean": "200 g"}, {})
    ]
    follow(ana)
    assert listed(ana) == {"leek": "1 piece", "bean": "30 g", "flour": "50 g"}

    change_meal(ana, id, day=TUESDAY)
    assert plan_changes(ana) == [("Pie", TUESDAY, "moved", {}, {}, {})]
    follow(ana)
    set_lines(pie, ana, [line("leek", 3, "piece"), line("flour", 50, "g")])
    assert plan_changes(ana) == [("Pie", TUESDAY, "changed", {"leek": "2 piece"}, {}, {})]
    follow(ana)
    remove_meal(ana, id)
    gone = ("Pie", TUESDAY, "removed", {}, {"flour": "50 g", "leek": "3 piece"}, {})
    assert plan_changes(ana) == [gone]
    follow(ana)
    assert listed(ana) == {"bean": "30 g"}
    assert plan_changes(ana) == [] and stored(ShoppingMeal) == 0


@pytest.mark.parametrize("becomes", [{"text": "Eating out"}, {"leftovers": True}])
def test_a_meal_that_isnt_cooked_any_more_needs_nothing(ana: User, becomes: dict) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece")])
    id = plan(ana, TUESDAY, stew)
    add_days(ana, TUESDAY)
    change_meal(ana, id, **becomes)
    [(_, _, what, _, less, _)] = plan_changes(ana)
    assert (what, less) == ("changed", {"leek": "2 piece"})
    follow(ana)
    assert listed(ana) == {}
    change_meal(ana, id, recipe_id=str(stew.id), servings=2, leftovers=False)
    follow(ana)
    assert listed(ana) == {"leek": "2 piece"}


def test_after_buying_only_what_a_meal_needs_more_is_offered(ana: User) -> None:
    lines = [line("leek", 2, "piece"), line("rice", 100, "g")]
    stew = make_recipe(ana, "stew", ingredients=lines)
    id = plan(ana, TUESDAY, stew, servings=2)
    add_days(ana, TUESDAY)
    tick(ana, "leek", "rice")
    finish(ana, leek="fridge", rice="cupboard")
    assert listed(ana) == {}

    # Both are in stock now, but only because they were bought for this.
    change_meal(ana, id, servings=3)
    set_lines(stew, ana, [*lines, line("cream", 100, "ml")])
    more = {"leek": "1 piece", "rice": "50 g", "cream": "150 ml"}
    assert plan_changes(ana) == [("Stew", TUESDAY, "changed", more, {}, {})]
    follow(ana)
    assert listed(ana) == {"leek": "1 piece", "cream": "150 ml", "rice": "50 g"}

    # Less than was bought: nothing to do, and what someone added since stays.
    change(ana, add=[new("leek", 5, "piece")])
    change_meal(ana, id, servings=1)
    follow(ana)
    assert listed(ana) == {"leek": "5 piece", "cream": "50 ml"}
    change_meal(ana, id, servings=2)
    follow(ana)
    assert listed(ana) == {"leek": "5 piece", "cream": "100 ml"}
    remove_meal(ana, id)
    follow(ana)
    assert listed(ana) == {"leek": "5 piece"}


def test_what_was_left_out_is_named_and_stays_out(ana: User) -> None:
    lines = [line("rice", 100, "g"), line("chive", 1, "bunch", optional=True)]
    bowl = make_recipe(ana, "bowl", ingredients=lines)
    pantry(ana, at_home("rice"))
    id = plan(ana, TUESDAY, bowl, servings=2)
    add_days(ana, TUESDAY)
    change_meal(ana, id, servings=4)
    left_out = {"rice": "100 g", "chive": "1 bunch"}
    assert plan_changes(ana) == [("Bowl", TUESDAY, "changed", {}, {}, left_out)]
    follow(ana)
    assert listed(ana) == {}
    # Once it isn't at home any more, what is needed on top is needed.
    pantry(ana, remove=("rice",))
    change_meal(ana, id, servings=6)
    follow(ana)
    assert listed(ana) == {"rice": "100 g"}


def test_what_is_in_the_basket_stays_when_a_meal_goes(ana: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece"), line("bean", 1, "can")])
    id = plan(ana, TUESDAY, stew)
    add_days(ana, TUESDAY)
    tick(ana, "leek")
    change_meal(ana, id, servings=1)
    follow(ana)
    assert listed(ana) == {"leek": "2 piece ✓", "bean": "0.5 can"}
    change_meal(ana, id, servings=2)
    follow(ana)
    assert listed(ana) == {"leek": "2 piece ✓", "bean": "1 can"}
    remove_meal(ana, id)
    follow(ana)
    assert listed(ana) == {"leek": "2 piece ✓"}


def test_what_a_member_said_about_an_amount_holds(ana: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 3, "piece")])
    id = plan(ana, TUESDAY, stew)
    add_days(ana, TUESDAY)
    # One is at home.
    change(ana, change=[{"name": "leek", "amounts": [{"amount": 2, "unit": "piece"}]}])
    assert listed(ana) == {"leek": "2 piece"} and plan_changes(ana) == []
    change_meal(ana, id, servings=4)
    follow(ana)
    assert listed(ana) == {"leek": "5 piece"}
    # Two more than the meal needs.
    change(ana, change=[{"name": "leek", "amounts": [{"amount": 7, "unit": "piece"}]}])
    remove_meal(ana, id)
    follow(ana)
    assert listed(ana) == {"leek": "2 piece"}


def test_two_meals_change_at_once(ana: User) -> None:
    """One doesn't need the item any more, the other one needs it now."""
    a = make_recipe(ana, "a", ingredients=[line("leek", 1, "piece")])
    b = make_recipe(ana, "b", ingredients=[line("bean", 1, "can")])
    first, second = plan(ana, MONDAY, a), plan(ana, TUESDAY, b)
    add_days(ana, MONDAY, TUESDAY)
    change_meal(ana, first, recipe_id=str(b.id))
    change_meal(ana, second, recipe_id=str(a.id))
    follow(ana)
    assert listed(ana) == {"leek": "1 piece", "bean": "1 can"}


def test_meals_that_are_over_are_not_reported(ana: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece")])
    old, moved = plan(ana, MONDAY, stew), plan(ana, MONDAY, stew)
    add_days(ana, MONDAY)
    set_lines(stew, ana, [line("leek", 4, "piece")])
    change_meal(ana, moved, day=FRIDAY)
    assert [c[1] for c in plan_changes(ana, today=TUESDAY)] == [FRIDAY]
    remove_meal(ana, old)
    follow(ana, today=TUESDAY)
    assert listed(ana) == {"leek": "6 piece"}


def test_a_recipe_that_is_gone_changes_nothing_and_is_named(ana: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece")])
    plan(ana, TUESDAY, stew)
    add_days(ana, TUESDAY)
    assert signed_in_client(ana).delete(f"/api/recipes/{stew.id}").status_code == 204
    assert plan_changes(ana) == []
    follow(ana)
    assert listed(ana) == {"leek": "2 piece"}
    gone = {"day": TUESDAY, "title": "Stew", "recipe_unavailable": True}
    assert needs(ana, TUESDAY)["unknown"] == [gone]


def test_days_are_checked(ana: User) -> None:
    client = signed_in_client(ana)
    many = [f"2026-12-{day}" for day in range(10, 25)]
    for days in ([], many, ["2026-02-30"]):
        assert client.post(f"{URL}/planned", json={"days": days}).status_code == 422
        assert client.get(f"{URL}/planned", params={"day": days}).status_code == 422
    assert client.get(f"{URL}/plan-changes").status_code == 422


# --- from a recipe --------------------------------------------------------------------------------


def test_a_recipe_is_added_for_chosen_servings_and_again(ana: User, ben: User, cleo: User) -> None:
    lines = [line("leek", 1, "piece"), line("rice", 100, "g"), line("chive", optional=True)]
    soup = make_recipe(ben, "soup", ingredients=lines)
    url = f"{URL}/recipes/{soup.id}"
    client = signed_in_client(ana)
    assert client.get(url, params={"servings": 2}).status_code == 404
    assert client.post(url, json={"servings": 2}).status_code == 404
    live_together(ana, ben)
    pantry(ana, at_home("rice"))
    preview = ok(client.get(url, params={"servings": 6}))
    assert [
        (n["name"], write(n["amounts"]), n["optional"], n["in_stock"], n["meals"]) for n in preview
    ] == [
        ("chive", "", True, False, ["Soup"]),
        ("leek", "3 piece", False, False, ["Soup"]),
        ("rice", "300 g", False, True, ["Soup"]),
    ]
    ok(client.post(url, json={"servings": 6}))
    assert listed(ana) == {"leek": "3 piece"}
    ok(client.post(url, json={"servings": 2, "take": [{"name": "rice"}]}))
    assert listed(ana) == {"leek": "4 piece", "rice": "100 g"}
    set_lines(soup, ben, [line("leek", 9, "piece")])
    assert plan_changes(ana) == []
    assert client.post(url, json={"servings": 0}).status_code == 422


# --- the pantry -----------------------------------------------------------------------------------


@pytest.mark.parametrize("state", ["low", "out"])
def test_marking_a_pantry_item_puts_it_on_the_list(ana: User, state: str) -> None:
    pantry(ana, at_home("milk", place="fridge"), at_home("rice", state))
    assert listed(ana) == {"rice": ""}
    pantry(ana, {"name": "milk", "state": state})
    assert listed(ana) == {"milk": "", "rice": ""}

    # Off until it is marked again; other changes don't count.
    change(ana, remove=["milk"])
    assert pantry_of(ana)["milk"] == (state, "fridge")
    pantry(ana, {"name": "milk", "note": "oat"})
    assert listed(ana) == {"rice": ""}
    pantry(ana, {"name": "milk", "state": state})
    assert listed(ana) == {"milk": "", "rice": ""}

    pantry(ana, {"name": "milk", "state": "in stock"}, remove=("rice",))
    assert listed(ana) == {}


def test_an_item_stays_while_something_else_asks_for_it(ana: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece")])
    plan(ana, TUESDAY, stew)
    pantry(ana, at_home("leek", "out"), at_home("egg", "low"))
    add_days(ana, TUESDAY)
    change(ana, add=[new("egg", 6, "piece")])
    pantry(ana, at_home("leek"), at_home("egg"))
    assert listed(ana) == {"leek": "2 piece", "egg": "6 piece"}


def test_undoing_a_pantry_removal_puts_a_low_item_back(ana: User) -> None:
    pantry(ana, at_home("milk", "low"))
    client = signed_in_client(ana)
    [removed] = ok(client.patch("/api/pantry", json={"remove": ["milk"]}))["removed"]
    assert listed(ana) == {}
    ok(client.post("/api/pantry/restore", json=removed))
    assert listed(ana) == {"milk": ""}


# --- ticking and buying ---------------------------------------------------------------------------


def test_more_of_a_ticked_item_unticks_it(ana: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece")])
    id = plan(ana, TUESDAY, stew)
    pantry(ana, at_home("leek"))

    def ticked() -> bool:
        return full(ana)["leek"]["ticked"]

    change(ana, add=[new("leek", 1, "piece")])
    tick(ana, "leek")
    assert ticked()
    change(ana, change=[{"name": "leek", "note": "thin", "amounts": [], "section": "other"}])
    assert ticked()
    for more in (
        lambda: add_days(ana, TUESDAY, take=[{"name": "leek"}]),
        lambda: change(ana, add=[new("leek")]),
        lambda: change(ana, change=[{"name": "leek", "amounts": [{"amount": 9, "unit": "piece"}]}]),
        lambda: pantry(ana, at_home("leek", "low")),
        lambda: (change_meal(ana, id, servings=3), follow(ana)),
    ):
        tick(ana, "leek")
        assert ticked()
        more()
        assert not ticked()
    # It was asked for already.
    tick(ana, "leek")
    pantry(ana, at_home("leek", "out"))
    assert ticked()


def test_done_shopping_moves_ticked_items_into_the_pantry(ana: User, ben: User) -> None:
    live_together(ana, ben)
    pantry(ana, at_home("milk", "out", "fridge"))
    change(ana, add=[new("dish soap"), new("pea"), new("egg"), new("oat")])
    tick(ana, "milk", "dish soap", "pea", "egg")
    finish(ana, dish_soap="none", pea="freezer", egg="fridge")
    assert listed(ben) == {"oat": ""}
    assert pantry_of(ben) == {
        "egg": ("in stock", "fridge"),
        "milk": ("in stock", "fridge"),
        "pea": ("in stock", "freezer"),
    }

    # The household remembers both kinds of answers.
    pantry(ana, remove=("pea",))
    change(ben, add=[new("dish soap"), new("pea")])
    shown_items = full(ben)
    assert [
        (shown_items[n]["place"], shown_items[n]["in_pantry"]) for n in ("dish soap", "pea")
    ] == [
        ("none", False),
        ("freezer", False),
    ]
    tick(ben, "dish soap", "pea")
    finish(ben)
    assert listed(ana) == {"oat": ""}
    assert pantry_of(ana)["pea"] == ("in stock", "freezer")
    assert "dish soap" not in pantry_of(ana)


def test_finishing_needs_a_place_for_what_is_new_and_leaves_the_rest_alone(ana: User) -> None:
    change(ana, add=[new("egg"), new("leek"), new("oat"), new("pea")])
    tick(ana, "egg", "leek", "oat")
    client = signed_in_client(ana)
    items = full(ana)
    refused = client.post(f"{URL}/finish", json={"items": [{"id": items["egg"]["id"]}]})
    assert refused.status_code == 422 and "egg" in refused.json()["detail"]
    assert set(listed(ana)) == {"egg", "leek", "oat", "pea"} and pantry_of(ana) == {}

    # Seen as ticked, but someone put it back; one that nobody saw as ticked; one that is gone.
    tick(ana, "leek", ticked=False)
    seen = [{"id": items[n]["id"], "place": "fridge"} for n in ("egg", "leek")]
    seen.append({"id": str(uuid.uuid4()), "place": "fridge"})
    ok(client.post(f"{URL}/finish", json={"items": seen}))
    assert listed(ana) == {"leek": "", "oat": " ✓", "pea": ""}
    assert set(pantry_of(ana)) == {"egg"}


def test_late_ticks(ana: User, ben: User) -> None:
    live_together(ana, ben)
    change(ana, add=[new("egg", 2, "piece"), new("milk"), new("oat")])
    items = full(ben)
    client = signed_in_client(ben)

    def late(name: str, ticked: bool = True) -> int:
        body = {"id": items[name]["id"], "version": items[name]["version"], "ticked": ticked}
        return client.post(f"{URL}/ticks", json={"ticks": [body]}).status_code

    # Bought and added again since: this is another one.
    tick(ana, "milk")
    finish(ana, milk="fridge")
    assert late("milk") == 200
    assert "milk" not in listed(ana)
    change(ana, add=[new("milk")])
    late("milk")
    assert listed(ana)["milk"] == ""
    # More is needed since.
    change(ana, add=[new("egg", 2, "piece")])
    late("egg")
    assert listed(ana)["egg"] == "4 piece"
    # On a list that he left.
    change(ana, add=[new("oat")])
    items = full(ben)
    move_out(ben)
    change(ben, add=[new("oat")])
    late("oat")
    assert listed(ana)["oat"] == listed(ben)["oat"] == ""
    assert late("oat", ticked=False) == 200


# --- whose it is ----------------------------------------------------------------------------------


def test_every_member_has_the_same_list_and_nobody_else_does(
    ana: User, ben: User, cleo: User
) -> None:
    live_together(ana, ben)
    change(ana, add=[new("rice"), new("egg")])
    change(ben, change=[{"name": "rice", "note": "brown"}], remove=["egg"])
    assert full(ana) == full(ben)
    assert (listed(ana), full(ana)["rice"]["note"]) == ({"rice": ""}, "brown")

    assert listed(cleo) == {}
    assert change(cleo, remove=["rice"], tick=["egg"])["not_found"] == ["rice", "egg"]
    client = signed_in_client(cleo)
    rice = full(ana)["rice"]
    seen = {"id": rice["id"], "version": rice["version"], "ticked": True}
    assert ok(client.post(f"{URL}/ticks", json={"ticks": [seen]})) == {"items": []}
    ok(client.post(f"{URL}/finish", json={"items": [{"id": rice["id"], "place": "fridge"}]}))
    assert listed(ana) == {"rice": ""}


def test_routes_need_a_session() -> None:
    nobody = TestClient(app)
    some = uuid.uuid4()
    for response in (
        nobody.get(URL),
        nobody.patch(URL, json={"add": [new("rice")]}),
        nobody.post(f"{URL}/ticks", json={"ticks": []}),
        nobody.post(f"{URL}/finish", json={"items": [{"id": str(some)}]}),
        nobody.post(f"{URL}/removed/{some}/restore"),
        nobody.get(f"{URL}/planned", params={"day": MONDAY}),
        nobody.post(f"{URL}/planned", json={"days": [MONDAY]}),
        nobody.get(f"{URL}/plan-changes", params={"today": MONDAY}),
        nobody.post(f"{URL}/plan-changes", json={"today": MONDAY}),
        nobody.get(f"{URL}/recipes/{some}", params={"servings": 1}),
        nobody.post(f"{URL}/recipes/{some}", json={"servings": 1}),
        nobody.get(f"{URL}/suggestions"),
    ):
        assert response.status_code == 401
    assert stored() == 0


def test_joining_brings_the_list_along_and_the_same_item_adds_up(ana: User, ben: User) -> None:
    stew = make_recipe(ben, "stew", ingredients=[line("leek", 2, "piece"), line("bean", 1, "can")])
    past, coming = plan(ben, MONDAY, stew), plan(ben, TUESDAY, stew)
    add_days(ben, MONDAY, TUESDAY)
    pantry(ben, at_home("milk", "low"))
    change(ben, add=[new("egg", 2, "piece", note="big"), new("tealight", section="household")])
    tick(ben, "egg")
    change(ana, add=[new("egg", 6, "piece", note="brown"), new("leek", 1, "piece")])
    tick(ana, "egg", "leek")

    live_together(ana, ben)
    assert TODAY == TUESDAY
    assert (
        listed(ana)
        == listed(ben)
        == {
            "leek": "5 piece",
            "bean": "2 can",
            "milk": "",
            "egg": "8 piece ✓",
            "tealight": "",
        }
    )
    items = full(ana)
    assert items["egg"]["note"] == "brown; big"
    assert items["tealight"]["section"] == "household"
    # The meal from today on is still followed; the earlier one didn't come along.
    assert plan_changes(ana) == []
    remove_meal(ana, coming)
    assert [c[:3] for c in plan_changes(ben, today=TUESDAY)] == [("Stew", TUESDAY, "removed")]
    follow(ben, today=TUESDAY)
    assert (listed(ana)["leek"], listed(ana)["bean"]) == ("3 piece", "1 can")
    assert past and stored() == 5
    # Marking the milk again works in the merged household.
    pantry(ana, at_home("milk"))
    assert "milk" not in listed(ben)


def test_joining_never_fails_because_of_the_limit(
    ana: User, ben: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shopping_items, "MAX_ITEMS", 2)
    change(ana, add=[new("a"), new("b")])
    change(ben, add=[new("c"), new("d")])
    live_together(ana, ben)
    assert set(listed(ana)) == {"a", "b", "c", "d"}
    change(ben, add=[new("a", 2, "g")], remove=["c"])
    body = {"add": [new("e"), new("f")]}
    assert signed_in_client(ben).patch(URL, json=body).status_code == 422
    assert set(listed(ana)) == {"a", "b", "d"}


@pytest.mark.parametrize("way", ["leaves", "is removed"])
def test_leaving_leaves_the_list_and_starts_an_empty_one(ana: User, ben: User, way: str) -> None:
    change(ben, add=[new("pea")])
    live_together(ana, ben)
    change(ana, add=[new("rice")])
    [removed] = change(ben, remove=["pea"])["removed"]
    move_out(ben, removed_by=None if way == "leaves" else ana)

    assert listed(ben) == {}
    undo = signed_in_client(ben).post(f"{URL}/removed/{removed['id']}/restore")
    assert undo.status_code == 422
    assert change(ben, tick=["rice"])["not_found"] == ["rice"]
    change(ben, add=[new("egg")])
    assert (listed(ana), listed(ben)) == ({"rice": ""}, {"egg": ""})


# --- at the same time -----------------------------------------------------------------------------

ROUNDS = 6


def sending(user: User, method: str, path: str = "", **body) -> Callable[[], int]:
    client = signed_in_client(user)
    return lambda: client.request(method, URL + path, json=body).status_code


def test_changes_at_once_all_stay(ana: User, ben: User) -> None:
    live_together(ana, ben)
    for n in range(1, ROUNDS + 1):
        change(ana, add=[new(name) for name in "abc"])
        a = full(ana)["a"]
        seen = {"id": a["id"], "version": a["version"], "ticked": True}
        answers = at_once(
            sending(ana, "POST", "/ticks", ticks=[seen]),
            sending(ben, "PATCH", change=[{"name": "b", "note": "two"}]),
            sending(ana, "PATCH", remove=["c"]),
            sending(ben, "PATCH", add=[new("a pie", 1, "piece"), new("egg", 1, "piece")]),
            sending(ana, "PATCH", add=[new("egg", 1, "piece"), new("a pie", 1, "piece")]),
        )
        assert answers == [200] * 5
        two = f"{2 * n} piece"
        assert listed(ana) == {"a": " ✓", "b": "", "a pie": two, "egg": two}
        assert full(ana)["b"]["note"] == "two"


def test_a_form_that_was_open_keeps_what_others_added(ana: User, ben: User) -> None:
    live_together(ana, ben)
    change(ana, add=[new("leek", 2, "piece")])
    seen = [{"amount": 2, "unit": "piece"}]
    change(ben, add=[new("leek", 4, "piece"), new("leek", 100, "g")])
    amounts = [{"amount": 3, "unit": "piece"}]
    change(ana, change=[{"name": "leek", "seen": seen, "amounts": amounts}])
    assert listed(ana) == {"leek": "100 g + 7 piece"}


def test_two_members_add_the_same_days_at_once(ana: User, ben: User) -> None:
    live_together(ana, ben)
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 1, "piece")])
    for n in range(1, ROUNDS + 1):
        plan(ana, TUESDAY, stew)
        days = {"days": [TUESDAY]}
        answers = at_once(*(sending(user, "POST", "/planned", **days) for user in (ana, ben)))
        assert answers == [200, 200]
        assert listed(ana) == {"leek": f"{n} piece"}


def test_a_change_while_joining_or_leaving_is_never_lost() -> None:
    for n in range(ROUNDS):
        a, b = (make_user(f"{name}{n}@example.com") for name in ("ana", "ben"))
        host, guest = signed_in_client(a), signed_in_client(b)
        host.post("/api/household/invitations", json={"email": b.email})
        [invitation] = guest.get("/api/invitations").json()

        def accept(client=guest, id=invitation["id"]) -> int:
            return client.post(f"/api/invitations/{id}/accept", json={"today": TODAY}).status_code

        assert at_once(accept, sending(b, "PATCH", add=[new("pea")])) == [200, 200]
        assert listed(a) == listed(b) == {"pea": ""}

        def leave(client=guest, id=b.id) -> int:
            return client.delete(f"/api/household/members/{id}").status_code

        assert at_once(leave, sending(b, "PATCH", add=[new("egg")])) == [200, 200]
        assert (set(listed(a)), set(listed(b))) in (({"egg", "pea"}, set()), ({"pea"}, {"egg"}))


def test_a_tick_waits_for_someone_who_is_leaving(ana: User, ben: User) -> None:
    live_together(ana, ben)
    change(ana, add=[new("egg")])
    egg = full(ben)["egg"]
    seen = {"id": egg["id"], "version": egg["version"], "ticked": True}
    with ThreadPoolExecutor(1) as pool, db.new_session() as s:
        leaving = s.get_one(User, ben.id)
        households._lock(s, leaving)
        leaving.household = Household()
        s.flush()
        answer = pool.submit(sending(ben, "POST", "/ticks", ticks=[seen]))
        with pytest.raises(StillWaiting):
            answer.result(timeout=0.5)
        s.commit()
        assert answer.result(timeout=10) == 200
    assert (listed(ana), listed(ben)) == ({"egg": ""}, {})
