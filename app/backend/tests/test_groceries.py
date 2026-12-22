"""The groceries through the API: to buy and at home, from the plan and recipes, ticking, and
joining and leaving."""

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as StillWaiting
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from helpers import (
    at_once,
    live_together,
    make_recipe,
    make_user,
    move_out,
    signed_in_client,
)
from sqlalchemy import func, select, update

from cepi_api import db, groceries, households
from cepi_api.groceries import shown
from cepi_api.main import app
from cepi_api.models import Grocery, Household, Recipe, User
from cepi_api.sections import section_of

URL = "/api/groceries"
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


def to_buy(user: User) -> dict[str, str]:
    """Each item's amount."""
    return {name: write(each["amounts"]) for name, each in full(user).items() if each["to_buy"]}


def at_home(user: User) -> set[str]:
    return {name for name, each in full(user).items() if not each["to_buy"]}


def tick(user: User, *names: str, ticked: bool = True, seen: dict | None = None) -> None:
    """`seen` is what the browser knew of the items, from `full`."""
    items = seen or full(user)
    ticks = [
        {"id": items[n]["id"], "version": items[n]["version"], "ticked": ticked} for n in names
    ]
    ok(signed_in_client(user).post(f"{URL}/ticks", json={"ticks": ticks}))


def line(item: str, amount: float | None = None, unit: str | None = None, **more) -> dict:
    return {"item": item, "amount": amount, "unit": unit, **more}


def plan(user: User, day: str, recipe: Recipe | None = None, **more) -> str:
    """Adds a meal; returns its id."""
    meal = {"day": day, **({"recipe_id": str(recipe.id)} if recipe else {}), **more}
    [added] = ok(signed_in_client(user).patch("/api/plan", json={"add": [meal]}))["added"]
    return added["id"]


def change_meal(user: User, id: str, **more) -> None:
    ok(signed_in_client(user).patch("/api/plan", json={"change": [{"id": id, **more}]}))


def needs(user: User, *days: str) -> dict:
    return ok(signed_in_client(user).get(f"{URL}/planned", params={"day": days}))


def add_days(user: User, *days: str, **picks) -> None:
    ok(signed_in_client(user).post(f"{URL}/planned", json={"days": days, **picks}))


def stored() -> int:
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(Grocery)) or 0


# --- to buy and at home ---------------------------------------------------------------------------


def test_adding_changing_and_removing(ana: User) -> None:
    assert full(ana) == {}
    change(ana, to_buy=[new("Dish  Soap", note="lemon"), new("egg", 6, "piece")])
    change(ana, at_home=[new(" RICE", note="brown")])
    assert to_buy(ana) == {"egg": "6 piece", "dish soap": ""}
    assert at_home(ana) == {"rice"}
    assert (full(ana)["dish soap"]["note"], full(ana)["rice"]["note"]) == ("lemon", "brown")

    change(ana, change=[{"name": "egg", "amounts": [{"amount": 10, "unit": "piece"}]}])
    change(ana, change=[{"name": "egg", "note": "free range"}, {"name": "rice", "note": ""}])
    egg = full(ana)["egg"]
    assert (write(egg["amounts"]), egg["note"]) == ("10 piece", "free range")
    assert full(ana)["rice"]["note"] == "" and at_home(ana) == {"rice"}
    change(ana, change=[{"name": "egg", "amounts": [], "note": ""}])
    assert (to_buy(ana)["egg"], full(ana)["egg"]["note"]) == ("", "")

    answer = change(ana, remove=["egg", "rice", "oat"], change=[{"name": "leek", "note": "x"}])
    assert [each["name"] for each in answer["items"]] == ["dish soap"]
    assert [each["name"] for each in answer["removed"]] == ["egg", "rice"]
    assert answer["not_found"] == ["oat", "leek"]


def test_an_item_is_either_to_buy_or_at_home(ana: User) -> None:
    change(ana, at_home=[new("rice", note="brown", section="other")])
    change(ana, to_buy=[new("Rice")])
    assert (to_buy(ana), at_home(ana)) == ({"rice": ""}, set())
    change(ana, to_buy=[new("rice", 500, "g")])
    change(ana, at_home=[new("rice")])
    assert (to_buy(ana), at_home(ana)) == ({}, {"rice"})
    rice = full(ana)["rice"]
    assert (rice["amounts"], rice["note"], rice["section"]) == ([], "brown", "other")
    # What was bought before doesn't count again.
    change(ana, to_buy=[new("rice", 1, "piece")])
    assert to_buy(ana) == {"rice": "1 piece"}
    assert stored() == 1


def test_amounts_add_up_by_unit(ana: User) -> None:
    change(ana, to_buy=[new("tomato", 200, "g")])
    change(ana, to_buy=[new("tomato", 1, "piece"), new("tomato", 50.5, "g")])
    assert to_buy(ana) == {"tomato": "251 g + 1 piece"}
    change(ana, to_buy=[new("tomato", note="ripe")])
    assert to_buy(ana) == {"tomato": "251 g + 1 piece"}
    amounts = [{"amount": 3, "unit": "piece"}, {"amount": 1, "unit": "can"}]
    change(ana, change=[{"name": "tomato", "amounts": amounts}])
    assert to_buy(ana) == {"tomato": "3 piece + 1 can"}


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


def test_when_an_item_was_changed_or_confirmed(ana: User) -> None:
    change(ana, at_home=[new("rice"), new("salt")])
    with db.new_session() as s:
        s.execute(update(Grocery).values(changed_at="2026-01-01T00:00:00Z"))
        s.commit()
    change(ana, at_home=[new("rice")])
    changed = {name: each["changed_at"][:4] for name, each in full(ana).items()}
    assert changed == {"rice": str(datetime.now(UTC).year), "salt": "2026"}
    assert full(ana)["rice"]["changed_at"] > full(ana)["salt"]["changed_at"]


def test_a_removal_can_be_undone_for_a_while(ana: User, ben: User) -> None:
    change(ana, to_buy=[new("leek", 100, "g", note="thin")], at_home=[new("rice", note="brown")])
    before = full(ana)
    removed = {r["name"]: r["id"] for r in change(ana, remove=["leek", "rice"])["removed"]}

    def undo(name: str, user: User = ana):
        return signed_in_client(user).post(f"{URL}/removed/{removed[name]}/restore")

    assert undo("leek", ben).status_code == 422
    ok(undo("leek"))
    ok(undo("rice"))
    ok(undo("rice"))
    assert full(ana) == before

    # Added again in the meantime: both count.
    change(ana, remove=["leek", "rice"])
    change(ana, to_buy=[new("leek", 1, "piece"), new("rice", 1, "piece")])
    ok(undo("leek"))
    ok(undo("rice"))
    assert to_buy(ana) == {"leek": "100 g + 1 piece", "rice": "1 piece"}
    assert full(ana)["rice"]["note"] == "brown"

    change(ana, to_buy=[new("egg")])
    removed = {r["name"]: r["id"] for r in change(ana, remove=["egg"])["removed"]}
    with db.new_session() as s:
        long_ago = datetime.now(UTC) - timedelta(hours=2)
        s.execute(update(Grocery).where(Grocery.name == "egg").values(removed_at=long_ago))
        s.commit()
    change(ana, remove=["leek"])
    assert stored() == 2  # the rice, and the leek for a while
    gone = undo("egg")
    assert gone.status_code == 422 and "Add it again" in gone.json()["detail"]


@pytest.mark.parametrize(
    "body",
    [
        {"to_buy": [new("  ")]},
        {"to_buy": [new("x" * 101)]},
        {"at_home": [new("nul\x00")]},
        {"at_home": [new("egg", note="x" * 101)]},
        {"at_home": [new("egg", 2, "piece")]},
        {"to_buy": [{"name": "egg", "amount": 2}]},
        {"to_buy": [{"name": "egg", "unit": "piece"}]},
        {"to_buy": [new("egg", 2, "kg")]},
        {"to_buy": [new("egg", -2, "piece")]},
        {"to_buy": [new("egg", section="garden")]},
        {"to_buy": [new("Rice")], "remove": ["rice"]},
        {"to_buy": [new("rice")], "at_home": [new("rice")]},
        {"change": [{"name": "rice"}, {"name": "Rice"}]},
        {"change": [{"name": "rice", "amounts": [{"amount": 1, "unit": "g"}] * 2}]},
    ],
)
def test_a_change_with_something_wrong_changes_nothing(ana: User, body: dict) -> None:
    change(ana, to_buy=[new("rice")])
    body = {**body, "to_buy": [new("salt"), *body.get("to_buy", [])]}
    assert signed_in_client(ana).patch(URL, json=body).status_code == 422
    assert to_buy(ana) == {"rice": ""} and stored() == 1


def test_groceries_have_a_limit(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(groceries, "MAX_ITEMS", 3)
    pie = make_recipe(ana, "pie", ingredients=[line("leek"), line("flour")])
    plan(ana, TUESDAY, pie)
    change(ana, to_buy=[new("a"), new("b")], at_home=[new("c")])
    client = signed_in_client(ana)
    for response in (
        client.patch(URL, json={"to_buy": [new("d")]}),
        client.patch(URL, json={"at_home": [new("d")]}),
        client.post(f"{URL}/planned", json={"days": [TUESDAY]}),
        client.post(f"{URL}/recipes/{pie.id}", json={"servings": 2}),
    ):
        assert response.status_code == 422
        assert "at most 3 items" in response.json()["detail"]
    assert set(full(ana)) == {"a", "b", "c"}
    assert needs(ana, TUESDAY)["already_added"] == []
    change(ana, to_buy=[new("a", 1, "g"), new("d")], remove=["b"])
    assert set(full(ana)) == {"a", "c", "d"}

    # Whoever has more, from before, can still change them, but not add any.
    monkeypatch.setattr(groceries, "MAX_ITEMS", 1)
    change(ana, at_home=[new("a")], remove=["d"])
    assert client.patch(URL, json={"to_buy": [new("e"), new("f")]}).status_code == 422


# --- sections and names ---------------------------------------------------------------------------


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


def test_items_come_by_section_and_a_changed_one_stays(ana: User) -> None:
    change(ana, to_buy=[new("gift wrap"), new("milk"), new("leek")], at_home=[new("apple")])
    assert list(full(ana)) == ["apple", "leek", "milk", "gift wrap"]
    change(ana, change=[{"name": "gift wrap", "section": "household"}])
    tick(ana, "gift wrap")
    assert full(ana)["gift wrap"]["section"] == "household"
    change(ana, to_buy=[new("gift wrap")])
    assert full(ana)["gift wrap"]["section"] == "household"


def test_suggestions_are_what_the_household_uses_most_with_its_usual_unit(
    ana: User, ben: User, cleo: User
) -> None:
    live_together(ana, ben)
    make_recipe(ben, "soup", ingredients=[line("Leek", 1, "piece"), line("salt")])
    make_recipe(ana, "pie", ingredients=[line("leek", 200, "g"), line("rice", 1, "cup")])
    make_recipe(ana, "stew", ingredients=[line("leek", 300, "g"), line("leek", 1, "piece")])
    make_recipe(cleo, "cake", ingredients=[line("flour"), line("flour", 1, "g")])
    change(cleo, to_buy=[new("sugar")])
    change(ana, to_buy=[new("dish soap", 2, "piece")], at_home=[new("salt"), new("oat")])
    change(ana, remove=["oat"])
    suggested = ok(signed_in_client(ana).get(f"{URL}/suggestions"))
    assert [(item["name"], item["unit"]) for item in suggested] == [
        ("leek", "g"),
        ("rice", "cup"),
        ("salt", None),
        ("dish soap", "piece"),
    ]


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
    change(ben, at_home=[new("rice")], to_buy=[new("carrot", 3, "piece")])

    preview = needs(ana, MONDAY, TUESDAY)
    assert [(m["day"], m["title"]) for m in preview["meals"]] == [
        (MONDAY, "Stew"),
        (TUESDAY, "Pie"),
    ]
    assert preview["unknown"] == [
        {"day": TUESDAY, "title": "Eating out", "recipe_unavailable": False}
    ]
    assert preview["already_added"] == []
    assert [
        (n["name"], write(n["amounts"]), n["optional"], n["at_home"], n["meals"])
        for n in preview["needs"]
    ] == [
        ("carrot", "75 g + 2 piece", False, False, ["Stew", "Pie"]),
        ("parsley", "", True, False, ["Stew"]),
        ("potato", "1100 g", False, False, ["Stew", "Pie"]),
        ("rice", "200 g", False, True, ["Stew"]),
        ("salt", "", False, False, ["Stew", "Pie"]),
    ]
    assert to_buy(ana) == {"carrot": "3 piece"}  # looking adds nothing

    add_days(ana, MONDAY, TUESDAY)
    expected = {"carrot": "75 g + 5 piece", "potato": "1100 g", "salt": ""}
    assert to_buy(ana) == to_buy(ben) == expected
    assert at_home(ana) == {"rice"}


def test_what_is_at_home_or_optional_is_added_only_when_selected(ana: User) -> None:
    lines = [
        line("rice", 100, "g"),
        line("chive", 1, "bunch", optional=True),
        line("leek", 1, "piece"),
        line("leek", 1, "piece", optional=True),
        line("oil", 1, "tbsp"),
    ]
    bowl = make_recipe(ana, "bowl", ingredients=lines)
    change(ana, at_home=[new("rice"), new("oil")])
    plan(ana, MONDAY, bowl)
    plan(ana, TUESDAY, bowl)
    add_days(ana, MONDAY)
    assert to_buy(ana) == {"leek": "1 piece"}
    take = [{"name": "rice"}, {"name": "chive", "optional": True}]
    add_days(ana, TUESDAY, take=take, leave=[{"name": "leek"}])
    assert to_buy(ana) == {"chive": "1 bunch", "leek": "1 piece", "rice": "100 g"}
    assert at_home(ana) == {"oil"}


def test_what_two_meals_need_and_is_at_home_is_taken_for_both(ana: User) -> None:
    bowl = make_recipe(ana, "bowl", ingredients=[line("rice", 100, "g")])
    change(ana, at_home=[new("rice")])
    plan(ana, MONDAY, bowl)
    plan(ana, TUESDAY, bowl)
    add_days(ana, MONDAY, TUESDAY, take=[{"name": "rice"}])
    assert to_buy(ana) == {"rice": "200 g"}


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
    assert preview["already_added"] == [{"day": MONDAY, "title": "Stew"}]

    # Also not after everything was bought, and used up.
    tick(ana, "leek")
    add_days(ana, MONDAY)
    assert (to_buy(ana), at_home(ana)) == ({}, {"leek"})

    # Another meal on that day is new.
    plan(ana, MONDAY, stew, servings=1)
    add_days(ana, MONDAY, take=[{"name": "leek"}])
    assert to_buy(ana) == {"leek": "1 piece", "salt": ""}


def test_the_groceries_stay_when_a_meal_changes_or_goes(ana: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece")])
    id = plan(ana, TUESDAY, stew, servings=2)
    add_days(ana, TUESDAY)
    before = full(ana)

    change_meal(ana, id, servings=4)
    change_meal(ana, id, day=FRIDAY, label="dinner")
    change_meal(ana, id, leftovers=True)
    change_meal(ana, id, leftovers=False, servings=6)
    change_meal(ana, id, recipe_id=str(stew.id))
    add_days(ana, TUESDAY, FRIDAY)
    assert full(ana) == before
    assert needs(ana, FRIDAY)["already_added"] == [{"day": FRIDAY, "title": "Stew"}]

    client = signed_in_client(ana)
    ok(client.patch("/api/plan", json={"remove": [id]}))
    assert full(ana) == before
    assert client.post(f"/api/plan/{id}/restore").status_code == 204
    add_days(ana, FRIDAY)
    assert full(ana) == before

    assert client.delete(f"/api/recipes/{stew.id}").status_code == 204
    add_days(ana, FRIDAY)
    assert full(ana) == before


def test_a_meal_that_gets_another_recipe_counts_as_not_added(ana: User) -> None:
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 2, "piece")])
    pie = make_recipe(ana, "pie", ingredients=[line("flour", 50, "g")])
    id = plan(ana, TUESDAY, stew)
    add_days(ana, TUESDAY)
    change_meal(ana, id, recipe_id=str(pie.id), servings=2)
    assert to_buy(ana) == {"leek": "2 piece"}
    add_days(ana, TUESDAY)
    assert to_buy(ana) == {"leek": "2 piece", "flour": "50 g"}
    # Also when it was something else in between.
    change_meal(ana, id, text="Eating out")
    change_meal(ana, id, recipe_id=str(pie.id), servings=2)
    add_days(ana, TUESDAY)
    assert to_buy(ana)["flour"] == "100 g"


def test_a_recipe_that_is_gone_is_named(ana: User) -> None:
    stew = make_recipe(ana, "stew")
    plan(ana, TUESDAY, stew)
    assert signed_in_client(ana).delete(f"/api/recipes/{stew.id}").status_code == 204
    gone = {"day": TUESDAY, "title": "Stew", "recipe_unavailable": True}
    assert needs(ana, TUESDAY)["unknown"] == [gone]
    add_days(ana, TUESDAY)
    assert full(ana) == {}


def test_days_are_checked(ana: User) -> None:
    client = signed_in_client(ana)
    many = [f"2026-12-{day}" for day in range(10, 25)]
    for days in ([], many, ["2026-02-30"]):
        assert client.post(f"{URL}/planned", json={"days": days}).status_code == 422
        assert client.get(f"{URL}/planned", params={"day": days}).status_code == 422


# --- from a recipe --------------------------------------------------------------------------------


def test_a_recipe_is_added_for_chosen_servings_and_again(ana: User, ben: User) -> None:
    lines = [line("leek", 1, "piece"), line("rice", 100, "g"), line("chive", optional=True)]
    soup = make_recipe(ben, "soup", ingredients=lines)
    url = f"{URL}/recipes/{soup.id}"
    client = signed_in_client(ana)
    assert client.get(url, params={"servings": 2}).status_code == 404
    assert client.post(url, json={"servings": 2}).status_code == 404
    live_together(ana, ben)
    change(ana, at_home=[new("rice")])
    preview = ok(client.get(url, params={"servings": 6}))
    assert [
        (n["name"], write(n["amounts"]), n["optional"], n["at_home"], n["meals"]) for n in preview
    ] == [
        ("chive", "", True, False, ["Soup"]),
        ("leek", "3 piece", False, False, ["Soup"]),
        ("rice", "300 g", False, True, ["Soup"]),
    ]
    ok(client.post(url, json={"servings": 6}))
    assert to_buy(ana) == {"leek": "3 piece"}
    ok(client.post(url, json={"servings": 2, "take": [{"name": "rice"}]}))
    assert to_buy(ana) == {"leek": "4 piece", "rice": "100 g"}
    assert client.post(url, json={"servings": 0}).status_code == 422


# --- ticking --------------------------------------------------------------------------------------


def test_a_tick_moves_an_item_home_and_unticking_brings_its_amounts_back(ana: User) -> None:
    change(ana, to_buy=[new("leek", 2, "piece", note="thin"), new("leek", 100, "g"), new("egg")])
    before = full(ana)
    tick(ana, "leek", "egg")
    assert (to_buy(ana), at_home(ana)) == ({}, {"leek", "egg"})
    leek = full(ana)["leek"]
    assert (leek["amounts"], write(leek["bought"])) == ([], "100 g + 2 piece")
    assert full(ana)["egg"]["bought"] == []

    # Twice is like once, and a change of the note in between doesn't matter.
    tick(ana, "leek")
    change(ana, change=[{"name": "leek", "note": "thick"}])
    tick(ana, "leek", "egg", ticked=False)
    tick(ana, "leek", ticked=False)
    after = full(ana)
    assert (after["leek"]["amounts"], after["leek"]["note"]) == (before["leek"]["amounts"], "thick")
    assert to_buy(ana) == {"egg": "", "leek": "100 g + 2 piece"}
    assert after["leek"]["bought"] is None


def test_what_was_bought_a_while_ago_is_only_at_home(ana: User) -> None:
    change(ana, to_buy=[new("leek", 2, "piece")], at_home=[new("rice")])
    tick(ana, "leek")
    assert full(ana)["leek"]["bought"] and full(ana)["rice"]["bought"] is None
    with db.new_session() as s:
        long_ago = datetime.now(UTC) - groceries.JUST_BOUGHT
        s.execute(update(Grocery).where(Grocery.bought_at.is_not(None)).values(bought_at=long_ago))
        s.commit()
    assert full(ana)["leek"]["bought"] is None
    assert at_home(ana) == {"leek", "rice"}


def test_late_ticks(ana: User, ben: User) -> None:
    live_together(ana, ben)
    change(ana, to_buy=[new("egg", 2, "piece"), new("milk"), new("oat"), new("pea")])
    seen = full(ben)

    # Bought and used up since.
    tick(ana, "milk")
    change(ana, to_buy=[new("milk")])
    tick(ben, "milk", seen=seen)
    # More is needed since, in any way.
    change(ana, to_buy=[new("egg", 2, "piece")])
    change(ana, change=[{"name": "oat", "amounts": [{"amount": 9, "unit": "g"}]}])
    tick(ben, "egg", "oat", seen=seen)
    assert to_buy(ana) == {"egg": "4 piece", "milk": "", "oat": "9 g", "pea": ""}
    # Removed and added again: this is another one.
    change(ana, remove=["pea"])
    tick(ben, "pea", seen=seen)
    change(ana, to_buy=[new("pea")])
    tick(ben, "pea", seen=seen)
    assert "pea" in to_buy(ana)
    # Late unticking doesn't bring old amounts back either.
    tick(ana, "egg")
    seen = full(ben)
    change(ana, to_buy=[new("egg", 1, "piece")])
    tick(ana, "egg")
    tick(ben, "egg", ticked=False, seen=seen)
    assert "egg" in at_home(ana)

    # In groceries that he left.
    seen = full(ben)
    move_out(ben)
    change(ben, to_buy=[new("oat")])
    tick(ben, "oat", seen=seen)
    assert (to_buy(ana)["oat"], to_buy(ben)["oat"]) == ("9 g", "")


def test_less_or_a_note_doesnt_make_a_tick_late(ana: User) -> None:
    change(ana, to_buy=[new("leek", 4, "piece")])
    seen = full(ana)
    amounts = [{"amount": 2, "unit": "piece"}]
    change(ana, change=[{"name": "leek", "amounts": amounts, "note": "thin", "section": "other"}])
    tick(ana, "leek", seen=seen)
    assert at_home(ana) == {"leek"}


# --- whose they are -------------------------------------------------------------------------------


def test_every_member_has_the_same_groceries_and_nobody_else_does(
    ana: User, ben: User, cleo: User
) -> None:
    live_together(ana, ben)
    change(ana, to_buy=[new("rice")], at_home=[new("egg")])
    change(ben, change=[{"name": "rice", "note": "brown"}], remove=["egg"])
    assert full(ana) == full(ben)
    assert (to_buy(ana), full(ana)["rice"]["note"]) == ({"rice": ""}, "brown")

    assert full(cleo) == {}
    assert change(cleo, remove=["rice"])["not_found"] == ["rice"]
    tick(cleo, "rice", seen=full(ana))
    assert to_buy(ana) == {"rice": ""}


def test_routes_need_a_session() -> None:
    nobody = TestClient(app)
    some = uuid.uuid4()
    for response in (
        nobody.get(URL),
        nobody.patch(URL, json={"to_buy": [new("rice")]}),
        nobody.post(f"{URL}/ticks", json={"ticks": []}),
        nobody.post(f"{URL}/removed/{some}/restore"),
        nobody.get(f"{URL}/planned", params={"day": MONDAY}),
        nobody.post(f"{URL}/planned", json={"days": [MONDAY]}),
        nobody.get(f"{URL}/recipes/{some}", params={"servings": 1}),
        nobody.post(f"{URL}/recipes/{some}", json={"servings": 1}),
        nobody.get(f"{URL}/suggestions"),
    ):
        assert response.status_code == 401
    assert stored() == 0


def test_whoever_joins_uses_the_households_and_their_own_are_gone(ana: User, ben: User) -> None:
    change(ben, to_buy=[new("egg", 2, "piece"), new("tealight")], at_home=[new("milk")])
    seen = full(ben)
    change(ana, to_buy=[new("egg", 6, "piece", note="brown")], at_home=[new("leek")])
    before = full(ana)
    live_together(ana, ben)
    assert full(ben) == full(ana) == before
    assert stored() == 2
    tick(ben, "egg", seen=seen)  # from before he joined
    assert full(ana) == before


@pytest.mark.parametrize("way", ["leaves", "is removed"])
def test_leaving_leaves_the_groceries_and_starts_with_none(ana: User, ben: User, way: str) -> None:
    live_together(ana, ben)
    change(ana, to_buy=[new("rice")], at_home=[new("pea")])
    [removed] = change(ben, remove=["pea"])["removed"]
    move_out(ben, removed_by=None if way == "leaves" else ana)

    assert full(ben) == {}
    undo = signed_in_client(ben).post(f"{URL}/removed/{removed['id']}/restore")
    assert undo.status_code == 422
    change(ben, to_buy=[new("egg")])
    assert (to_buy(ana), to_buy(ben)) == ({"rice": ""}, {"egg": ""})


# --- at the same time -----------------------------------------------------------------------------

ROUNDS = 6


def sending(user: User, method: str, path: str = "", **body) -> Callable[[], int]:
    client = signed_in_client(user)
    return lambda: client.request(method, URL + path, json=body).status_code


def test_changes_at_once_all_stay(ana: User, ben: User) -> None:
    live_together(ana, ben)
    change(ana, at_home=[new("rice")])
    for n in range(1, ROUNDS + 1):
        change(ana, to_buy=[new(name) for name in "abc"])
        a = full(ana)["a"]
        seen = {"id": a["id"], "version": a["version"], "ticked": True}
        answers = at_once(
            sending(ana, "POST", "/ticks", ticks=[seen]),
            sending(ben, "PATCH", change=[{"name": "b", "note": "two"}]),
            sending(ana, "PATCH", remove=["c"]),
            sending(ben, "PATCH", to_buy=[new("a pie", 1, "piece"), new("egg", 1, "piece")]),
            sending(ana, "PATCH", to_buy=[new("egg", 1, "piece"), new("a pie", 1, "piece")]),
        )
        assert answers == [200] * 5
        two = f"{2 * n} piece"
        assert to_buy(ana) == {"b": "", "a pie": two, "egg": two}
        assert at_home(ana) == {"a", "rice"}
        assert full(ana)["b"]["note"] == "two"


def test_more_is_needed_while_someone_ticks(ana: User, ben: User) -> None:
    """Whichever comes first, what is needed on top is to buy."""
    live_together(ana, ben)
    for _ in range(ROUNDS):
        change(ana, to_buy=[new("egg", 2, "piece")])
        egg = full(ana)["egg"]
        seen = {"id": egg["id"], "version": egg["version"], "ticked": True}
        at_once(
            sending(ana, "POST", "/ticks", ticks=[seen]),
            sending(ben, "PATCH", to_buy=[new("egg", 3, "piece")]),
        )
        assert to_buy(ana)["egg"] in ("3 piece", "5 piece")
        change(ana, remove=["egg"])


def test_a_form_that_was_open_keeps_what_others_did(ana: User, ben: User) -> None:
    live_together(ana, ben)
    change(ana, to_buy=[new("leek", 2, "piece")])
    seen = [{"amount": 2, "unit": "piece"}]
    change(ben, to_buy=[new("leek", 4, "piece"), new("leek", 100, "g")])
    amounts = [{"amount": 3, "unit": "piece"}]
    change(ana, change=[{"name": "leek", "seen": seen, "amounts": amounts}])
    assert to_buy(ana) == {"leek": "100 g + 7 piece"}
    # Bought while a form with only a new note was open.
    seen = full(ana)["leek"]["amounts"]
    tick(ben, "leek")
    change(ana, change=[{"name": "leek", "seen": seen, "amounts": seen, "note": "thin"}])
    assert at_home(ana) == {"leek"} and full(ana)["leek"]["note"] == "thin"


def test_two_members_add_the_same_days_at_once(ana: User, ben: User) -> None:
    live_together(ana, ben)
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 1, "piece")])
    for n in range(1, ROUNDS + 1):
        plan(ana, TUESDAY, stew)
        days = {"days": [TUESDAY]}
        answers = at_once(*(sending(user, "POST", "/planned", **days) for user in (ana, ben)))
        assert answers == [200, 200]
        assert to_buy(ana) == {"leek": f"{n} piece"}


def test_a_change_while_joining_or_leaving_is_in_one_of_the_two(web: TestClient) -> None:
    for n in range(ROUNDS):
        a, b = (make_user(f"{name}{n}@example.com") for name in ("ana", "ben"))
        host, guest = signed_in_client(a), signed_in_client(b)
        host.post("/api/household/invitations", json={"email": b.email})
        [invitation] = guest.get("/api/invitations").json()

        def accept(client=guest, id=invitation["id"]) -> int:
            return client.post(f"/api/invitations/{id}/accept").status_code

        # Before joining it is one of the things that are gone then.
        assert at_once(accept, sending(b, "PATCH", to_buy=[new("pea")])) == [200, 200]
        assert to_buy(a) == to_buy(b) and set(to_buy(a)) <= {"pea"}
        change(a, remove=["pea"])

        def leave(client=guest, id=b.id) -> int:
            return client.delete(f"/api/household/members/{id}").status_code

        assert at_once(leave, sending(b, "PATCH", to_buy=[new("egg")])) == [200, 200]
        assert (set(to_buy(a)), set(to_buy(b))) in (({"egg"}, set()), (set(), {"egg"}))


def test_a_tick_waits_for_someone_who_is_leaving(ana: User, ben: User) -> None:
    live_together(ana, ben)
    change(ana, to_buy=[new("egg")])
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
    assert (to_buy(ana), full(ben)) == ({"egg": ""}, {})
