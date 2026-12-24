"""The groceries through the API: to buy, usual, from recipes, ticking, and
joining and leaving."""

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as StillWaiting
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from helpers import (
    add_invitation,
    at_once,
    live_together,
    make_recipe,
    make_user,
    move_out,
    refusal,
    signed_in_client,
)
from sqlalchemy import func, select, update

from cepi_api import db, groceries, households, sections, sections_hr
from cepi_api.groceries import shown
from cepi_api.language import LANGUAGES
from cepi_api.main import app
from cepi_api.models import (
    BoughtItem,
    Grocery,
    Household,
    ItemSection,
    LeftOutItem,
    Recipe,
    User,
    UsualItem,
)
from cepi_api.sections import section_of

URL = "/api/groceries"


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


def ticked_off(user: User) -> set[str]:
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


def add_recipe(user: User, recipe: Recipe, **picks) -> None:
    body = {"servings": recipe.servings, **picks}
    ok(signed_in_client(user).post(f"{URL}/recipes/{recipe.id}", json=body))


def stored() -> int:
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(Grocery)) or 0


# --- to buy ---------------------------------------------------------------------------------------


def test_adding_changing_and_removing(ana: User) -> None:
    assert full(ana) == {}
    change(ana, to_buy=[new("Dish  Soap", note="lemon"), new("egg", 6, "piece")])
    change(ana, to_buy=[new(" RICE", note="brown")])
    assert to_buy(ana) == {"egg": "6 piece", "dish soap": "", "rice": ""}
    assert (full(ana)["dish soap"]["note"], full(ana)["rice"]["note"]) == ("lemon", "brown")

    change(ana, change=[{"name": "egg", "amounts": [{"amount": 10, "unit": "piece"}]}])
    change(ana, change=[{"name": "egg", "note": "free range"}, {"name": "rice", "note": ""}])
    egg = full(ana)["egg"]
    assert (write(egg["amounts"]), egg["note"]) == ("10 piece", "free range")
    assert full(ana)["rice"]["note"] == ""
    change(ana, change=[{"name": "egg", "amounts": [], "note": ""}])
    assert (to_buy(ana)["egg"], full(ana)["egg"]["note"]) == ("", "")

    answer = change(ana, remove=["egg", "rice", "oat"], change=[{"name": "leek", "note": "x"}])
    assert [each["name"] for each in answer["items"]] == ["dish soap"]
    assert [each["name"] for each in answer["removed"]] == ["egg", "rice"]
    assert answer["not_found"] == ["oat", "leek"]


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


def test_a_removal_can_be_undone_for_a_while(ana: User, ben: User) -> None:
    change(ana, to_buy=[new("leek", 100, "g", note="thin"), new("rice", note="brown")])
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
    assert (gone.status_code, gone.json()) == (422, refusal("item_is_gone"))


@pytest.mark.parametrize(
    "body",
    [
        {"to_buy": [new("  ")]},
        {"to_buy": [new("x" * 101)]},
        {"to_buy": [new("nul\x00")]},
        {"to_buy": [new("egg", note="x" * 101)]},
        {"at_home": [new("egg")]},
        {"to_buy": [{"name": "egg", "amount": 2}]},
        {"to_buy": [{"name": "egg", "unit": "piece"}]},
        {"to_buy": [new("egg", 2, "kg")]},
        {"to_buy": [new("egg", -2, "piece")]},
        {"to_buy": [new("egg", section="garden")]},
        {"to_buy": [new("Rice")], "remove": ["rice"]},
        {"bought": ["rice"], "remove": ["rice"]},
        {"to_buy": [new("rice")], "change": [{"name": "rice"}]},
        {"change": [{"name": "rice"}, {"name": "Rice"}]},
        {"usual": ["egg"], "not_usual": ["Egg"]},
        {"usual": ["egg", "Egg"]},
        {"usual": ["  "]},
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
    change(ana, to_buy=[new("a"), new("b"), new("c")])
    client = signed_in_client(ana)
    for response in (
        client.patch(URL, json={"to_buy": [new("d")]}),
        client.post(f"{URL}/recipes/{pie.id}", json={"servings": 2}),
    ):
        assert response.status_code == 422
        assert response.json() == refusal("too_many_items", max=3)
    assert set(full(ana)) == {"a", "b", "c"}
    change(ana, to_buy=[new("a", 1, "g"), new("d")], remove=["b"])
    assert set(full(ana)) == {"a", "c", "d"}

    # Whoever has more, from before, can still change them, but not add any.
    monkeypatch.setattr(groceries, "MAX_ITEMS", 1)
    change(ana, to_buy=[new("a")], remove=["d"])
    assert client.patch(URL, json={"to_buy": [new("e"), new("f")]}).status_code == 422


# --- what is usual --------------------------------------------------------------------------------


def usual(user: User) -> list[str]:
    return [each["name"] for each in ok(signed_in_client(user).get(URL))["usual"]]


def test_what_is_usual_stays_wherever_the_item_goes(ana: User) -> None:
    done = change(ana, to_buy=[new("Milk", 2, "can")], usual=[" MILK ", "leek"])
    assert done["usual"] == [
        {"name": "leek", "section": "produce", "section_known": True},
        {"name": "milk", "section": "dairy and eggs", "section_known": True},
    ]
    assert to_buy(ana) == {"milk": "2 can"}  # the leek is only usual
    change(ana, usual=["milk"])  # again
    tick(ana, "milk")
    assert usual(ana) == ["leek", "milk"]
    change(ana, to_buy=[new("milk")])
    [removed] = change(ana, remove=["milk"])["removed"]
    assert (full(ana), usual(ana)) == ({}, ["leek", "milk"])
    ok(signed_in_client(ana).post(f"{URL}/removed/{removed['id']}/restore"))
    assert usual(ana) == ["leek", "milk"]

    done = change(ana, not_usual=["Milk", "sugar"])
    assert (done["not_found"], usual(ana)) == (["sugar"], ["leek"])
    assert to_buy(ana) == {"milk": ""}


def test_a_usual_item_is_in_the_section_someone_chose(ana: User) -> None:
    change(ana, to_buy=[new("candle", section="household")], usual=["candle"])
    listed = ok(signed_in_client(ana).get(URL))["usual"]
    assert listed == [{"name": "candle", "section": "household", "section_known": True}]
    assert change(ana, remove=["candle"])["usual"] == listed


def test_any_number_of_items_can_be_usual(ana: User) -> None:
    names = [f"item {n:03}" for n in range(groceries.MAX_ITEMS + 50)]
    change(ana, usual=names[:200])
    change(ana, usual=names[200:])
    assert usual(ana) == names
    change(ana, to_buy=[new("rice")])  # they don't count as groceries
    assert to_buy(ana) == {"rice": ""}


def test_what_is_usual_is_combined_when_someone_joins(ana: User, ben: User, cleo: User) -> None:
    change(ana, usual=["milk", "rice"])
    change(ben, usual=["leek", "milk"], to_buy=[new("leek")])
    change(cleo, usual=["coffee"])
    live_together(ana, ben)
    assert usual(ana) == usual(ben) == ["leek", "milk", "rice"]
    assert full(ana) == {}  # Ben's groceries are gone all the same
    assert usual(cleo) == ["coffee"]

    # It is the household's from then on.
    move_out(ben)
    assert (usual(ana), usual(ben)) == (["leek", "milk", "rice"], [])
    with db.new_session() as s:
        assert s.scalar(select(func.count()).select_from(UsualItem)) == 4


def test_members_make_the_same_item_usual_at_once(ana: User, ben: User) -> None:
    live_together(ana, ben)
    assert at_once(*[sending(who, "PATCH", usual=["milk"]) for who in (ana, ben)] * 3) == [200] * 6
    assert usual(ana) == ["milk"]


# --- sections and names ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "section"),
    [
        ("leek", "produce"),
        ("red onion", "produce"),
        ("cherry tomatoes", "produce"),
        ("chicken breast", "meat and fish"),
        ("ground beef", "meat and fish"),
        ("salmon fillet", "meat and fish"),
        ("greek yogurt", "dairy and eggs"),
        ("onion powder", "oils, sauces and spices"),
        ("dried basil", "oils, sauces and spices"),
        ("canned tuna", "tins and jars"),
        ("coconut milk", "tins and jars"),
        ("frozen pea", "frozen"),
        ("dish soap", "household"),
        ("fabric conditioner", "household"),
        ("hand soap", "personal care"),
        ("toothpaste", "personal care"),
        ("sun cream", "personal care"),
        ("nappies", "baby and pets"),
        ("dry cat food", "baby and pets"),
        ("cat food", "baby and pets"),
        ("dog biscuits", "baby and pets"),
        ("baby spinach", "produce"),
        ("hot dog buns", "bakery"),
        ("birthday card", "other"),
    ],
)
def test_common_items_have_a_section(name: str, section: str) -> None:
    assert section_of(name, "en") == section


@pytest.mark.parametrize(
    ("name", "section"),
    [
        ("crveni luk", "produce"),
        ("jabuke", "produce"),
        ("krastavci", "produce"),
        ("cesnjak", "produce"),
        ("đumbir", "produce"),
        ("djumbir", "produce"),
        ("limunov sok", "produce"),
        ("narančin sok", "drinks"),
        ("pileća prsa", "meat and fish"),
        ("mljeveno juneće meso", "meat and fish"),
        ("goveđi odrezak", "meat and fish"),
        ("jaja", "dairy and eggs"),
        ("kiselo vrhnje", "dairy and eggs"),
        ("sir trapist", "dairy and eggs"),
        ("integralni kruh", "bakery"),
        ("oštro brašno", "pasta, rice and baking"),
        ("suha tjestenina", "pasta, rice and baking"),
        ("prašak za pecivo", "pasta, rice and baking"),
        ("prašak za rublje", "household"),
        ("pašta od rajčice", "tins and jars"),
        ("kiseli krastavci", "tins and jars"),
        ("grah iz konzerve", "tins and jars"),
        ("maslinovo ulje", "oils, sauces and spices"),
        ("mljeveni đumbir", "oils, sauces and spices"),
        ("sušeni bosiljak", "oils, sauces and spices"),
        ("suhe šljive", "snacks and sweets"),
        ("orasi", "snacks and sweets"),
        ("mljevena kava", "drinks"),
        ("pivo u limenci", "drinks"),
        ("smrznuti grašak", "frozen"),
        ("smrznuta malina", "frozen"),
        ("duboko smrznuto povrće", "frozen"),
        ("vreće za smeće", "household"),
        ("mlijeko za tijelo", "personal care"),
        ("vlažne maramice", "personal care"),
        ("hrana za mačke", "baby and pets"),
        ("pelene", "baby and pets"),
        ("rođendanska čestitka", "other"),
        # The same word in both languages, or nearly.
        ("pita", "bakery"),
        ("paprika", "oils, sauces and spices"),
        ("dimljena paprika", "oils, sauces and spices"),
        ("smoked paprika", "oils, sauces and spices"),
        ("crvena paprika", "produce"),
        ("paprike", "produce"),
        ("pasta sauce", "oils, sauces and spices"),
        ("smrznuti mango", "frozen"),
    ],
)
def test_common_items_have_a_section_in_croatian(name: str, section: str) -> None:
    assert section_of(name, "en") == section


def test_every_name_in_the_croatian_table_is_found_in_its_section() -> None:
    names = {
        " ".join(name.split()): section
        for section, names in sections_hr._ITEMS.items()
        for name in names.split(",")
    }
    assert {name for name, section in names.items() if section_of(name, "hr") != section} == set()
    # Names that the two tables put in different places; the English one comes first.
    differ = {n for n, s in sections._TABLE.items() if sections_hr.surely(n) not in (None, s)}
    assert differ == {"paprika", "sole"}  # a vegetable in Croatian, and "sol" is salt


def test_groceries_are_in_the_order_of_the_alphabet_also_with_accents(ana: User) -> None:
    change(ana, to_buy=[new(name) for name in ("šljiva", "tikvica", "češnjak", "dinja", "đumbir")])
    assert list(full(ana)) == ["češnjak", "dinja", "đumbir", "šljiva", "tikvica"]


def section(user: User, name: str) -> str:
    """Where the item is when it is needed again."""
    change(user, to_buy=[new(name)])
    return full(user)[name]["section"]


def test_a_chosen_section_is_remembered_when_the_item_is_gone(ana: User, ben: User) -> None:
    change(ana, to_buy=[new("gift wrap", section="household"), new("milk"), new("candle")])
    change(ana, change=[{"name": "milk", "section": "drinks"}])
    change(ana, remove=["gift wrap", "milk"])
    assert section(ana, "gift wrap") == "household"
    assert section(ana, "milk") == "drinks"
    assert section(ana, "candle") == "other"
    assert section(ben, "milk") == "dairy and eggs"

    # The last choice counts, and the usual section is no choice.
    twice = [new("candle", section="bakery"), new("candle", 2, "piece", section="household")]
    change(ana, to_buy=twice, change=[{"name": "milk", "section": "dairy and eggs"}])
    assert section(ana, "candle") == "household"
    assert section(ana, "milk") == "dairy and eggs"
    with db.new_session() as s:
        assert set(s.scalars(select(ItemSection.name))) == {"candle", "gift wrap"}


def test_paprika_alone_goes_by_the_language_of_the_reader(ana: User) -> None:
    ivo = make_user("ivo@example.com", language="hr")
    live_together(ana, ivo)
    change(ana, to_buy=[new("paprika"), new("mljevena paprika"), new("crvena paprika")])
    spice = "oils, sauces and spices"
    for reader, alone in ((ana, spice), (ivo, "produce")):
        found = {name: item["section"] for name, item in full(reader).items()}
        assert found == {
            "paprika": alone,
            "mljevena paprika": spice,
            "crvena paprika": "produce",
        }

    # What someone chooses holds for everyone, also when CEPI would say it to them anyway.
    for chosen in ("produce", spice):
        change(ivo, change=[{"name": "paprika", "section": chosen}])
        assert [full(each)["paprika"]["section"] for each in (ana, ivo)] == [chosen, chosen]


@pytest.mark.parametrize(
    "name", ["slatka paprika", "dimljena paprika", "paprika slatka", "paprika u prahu"]
)
def test_the_spice_is_the_spice_in_both_languages(name: str) -> None:
    assert {section_of(name, language) for language in LANGUAGES} == {"oils, sauces and spices"}


def test_it_says_which_items_it_does_not_know(ana: User) -> None:
    def unknown() -> list[str]:
        found = ok(signed_in_client(ana).get(URL))
        return [x["name"] for x in found["items"] + found["usual"] if not x["section_known"]]

    change(ana, to_buy=[new("candle"), new("leek")], usual=["candle", "birthday card", "milk"])
    assert unknown() == ["candle", "birthday card", "candle"]
    # What is only usual can move too, and "other" is an answer.
    moved = [
        {"name": "birthday card", "section": "household"},
        {"name": "candle", "section": "other"},
    ]
    assert change(ana, change=moved)["not_found"] == []
    assert unknown() == []
    change(ana, remove=["candle"])
    assert section(ana, "candle") == "other" and unknown() == []

    # Nothing else can be said of it, nor of what is nowhere.
    wrong = [
        {"name": "milk", "section": "drinks", "note": "cold"},
        {"name": "sugar", "section": "drinks"},
    ]
    assert change(ana, change=wrong)["not_found"] == ["milk", "sugar"]
    assert section(ana, "milk") == "dairy and eggs"


def test_chosen_sections_are_combined_when_someone_joins(ana: User, ben: User) -> None:
    change(ana, to_buy=[new("candle", section="household")])
    change(ben, to_buy=[new("candle", section="bakery"), new("gift wrap", section="household")])
    live_together(ana, ben)
    assert section(ben, "candle") == section(ana, "gift wrap") == "household"
    move_out(ben)
    assert section(ben, "candle") == "other"


def test_items_come_by_section_and_a_changed_one_stays(ana: User) -> None:
    change(ana, to_buy=[new("gift wrap"), new("milk"), new("leek"), new("apple")])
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
    change(ana, to_buy=[new("dish soap", 2, "piece"), new("salt"), new("oat")])
    change(ana, remove=["oat"], usual=["rice", "washing powder"])
    suggested = ok(signed_in_client(ana).get(f"{URL}/suggestions"))
    assert [(item["name"], item["unit"]) for item in suggested] == [
        ("leek", "g"),
        ("rice", "cup"),
        ("salt", None),
        ("dish soap", "piece"),
        ("washing powder", None),
    ]


# --- from a recipe --------------------------------------------------------------------------------


def left_out(user: User, recipe: Recipe) -> list[str]:
    """What isn't selected at first because it was left out before."""
    url = f"{URL}/recipes/{recipe.id}"
    needs = ok(signed_in_client(user).get(url, params={"servings": 2}))
    return [need["name"] for need in needs if need["left_out"]]


def test_what_was_left_out_of_a_recipe_is_left_out_of_the_next(ana: User, ben: User) -> None:
    lines = [line("Salt"), line("rice", 100, "g"), line("leek", 1, "piece")]
    bowl = make_recipe(ana, "bowl", ingredients=[*lines, line("chive", optional=True)])
    soup = make_recipe(ana, "soup", ingredients=[line("salt"), line("carrot")])
    bens = make_recipe(ben, "stew", ingredients=[line("salt")])
    add_recipe(ana, bowl, leave=[{"name": "salt"}, {"name": "rice"}])
    assert to_buy(ana) == {"leek": "1 piece"}
    assert (left_out(ana, bowl), left_out(ana, soup)) == (["rice", "salt"], ["salt"])
    assert left_out(ben, bens) == []

    # They are left out without saying so again, until someone selects them.
    add_recipe(ana, soup)
    add_recipe(ana, bowl, take=[{"name": "rice"}])
    assert to_buy(ana) == {"carrot": "", "leek": "2 piece", "rice": "100 g"}
    assert left_out(ana, bowl) == ["salt"]
    add_recipe(ana, soup, take=[{"name": "salt"}])
    assert "salt" in to_buy(ana) and left_out(ana, bowl) == []


def test_what_is_optional_is_added_only_when_selected_and_not_remembered(ana: User) -> None:
    leek = line("leek", 1, "piece")
    lines = [line("chive", 1, "bunch", optional=True), leek, leek | {"optional": True}]
    bowl = make_recipe(ana, "bowl", ingredients=lines)
    pie = make_recipe(ana, "pie", ingredients=[line("chive"), leek])
    add_recipe(ana, bowl)
    assert to_buy(ana) == {"leek": "1 piece"}
    assert left_out(ana, pie) == []
    add_recipe(ana, bowl, take=[{"name": "chive", "optional": True}], leave=[{"name": "leek"}])
    assert to_buy(ana) == {"chive": "1 bunch", "leek": "1 piece"}
    assert left_out(ana, pie) == ["leek"]


def test_what_is_left_out_belongs_to_the_household(ana: User, ben: User) -> None:
    bowl = make_recipe(ana, "bowl", ingredients=[line("salt"), line("oil")])
    toast = make_recipe(ben, "toast", ingredients=[line("oil")])
    add_recipe(ana, bowl, leave=[{"name": "salt"}])
    add_recipe(ben, toast, leave=[{"name": "oil"}])
    live_together(ana, ben)
    assert left_out(ana, bowl) == left_out(ben, bowl) == ["salt"]
    move_out(ben)
    assert left_out(ben, toast) == []
    with db.new_session() as s:
        assert list(s.scalars(select(LeftOutItem.name))) == ["salt"]


def test_a_recipe_is_added_for_chosen_servings_and_again(ana: User, ben: User) -> None:
    lines = [line("leek", 1, "piece"), line("rice", 100, "g"), line("chive", optional=True)]
    soup = make_recipe(ben, "soup", ingredients=lines)
    url = f"{URL}/recipes/{soup.id}"
    client = signed_in_client(ana)
    assert client.get(url, params={"servings": 2}).status_code == 404
    assert client.post(url, json={"servings": 2}).status_code == 404
    live_together(ana, ben)
    ok(client.post(url, json={"servings": 2, "leave": [{"name": "rice"}, {"name": "leek"}]}))
    ok(client.post(url, json={"servings": 2, "take": [{"name": "leek"}]}))
    change(ana, remove=["leek"])
    preview = ok(client.get(url, params={"servings": 6}))
    assert [(n["name"], write(n["amounts"]), n["optional"], n["left_out"]) for n in preview] == [
        ("chive", "", True, False),
        ("leek", "3 piece", False, False),
        ("rice", "300 g", False, True),
    ]
    ok(client.post(url, json={"servings": 6}))
    assert to_buy(ana) == {"leek": "3 piece"}
    ok(client.post(url, json={"servings": 2, "take": [{"name": "rice"}]}))
    assert to_buy(ana) == {"leek": "4 piece", "rice": "100 g"}
    assert client.post(url, json={"servings": 0}).status_code == 422


# --- ticking --------------------------------------------------------------------------------------


def test_a_tick_takes_an_item_off_and_unticking_brings_its_amounts_back(ana: User) -> None:
    change(ana, to_buy=[new("leek", 2, "piece", note="thin"), new("leek", 100, "g"), new("egg")])
    before = full(ana)
    tick(ana, "leek", "egg")
    assert (to_buy(ana), ticked_off(ana)) == ({}, {"leek", "egg"})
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


def test_what_was_ticked_off_a_while_ago_is_gone(ana: User) -> None:
    change(ana, to_buy=[new("leek", 2, "piece"), new("rice")])
    tick(ana, "leek")
    assert full(ana)["leek"]["bought"] and full(ana)["rice"]["bought"] is None
    seen = full(ana)
    with db.new_session() as s:
        long_ago = datetime.now(UTC) - groceries.JUST_BOUGHT
        s.execute(update(Grocery).where(Grocery.bought_at.is_not(None)).values(bought_at=long_ago))
        s.commit()
    assert set(full(ana)) == {"rice"}
    tick(ana, "leek", ticked=False, seen=seen)
    assert set(full(ana)) == {"rice"} and stored() == 1
    change(ana, to_buy=[new("leek")])
    assert to_buy(ana) == {"leek": "", "rice": ""}


def history(user: User) -> list[tuple[str, dict]]:
    with db.new_session() as s:
        rows = s.scalars(
            select(BoughtItem)
            .join(User, User.household_id == BoughtItem.household_id)
            .where(User.id == user.id)
            .order_by(BoughtItem.bought_at, BoughtItem.name)
        )
        return [(row.name, row.amounts) for row in rows]


def test_what_was_bought_is_kept_when_the_item_is_gone(ana: User, ben: User) -> None:
    live_together(ana, ben)
    change(ana, to_buy=[new("leek", 2, "piece"), new("rice"), new("egg"), new("oat")])
    tick(ana, "leek", "rice")
    tick(ben, "leek")  # twice is once
    tick(ben, "rice", ticked=False)
    assert history(ana) == [("leek", {"piece": 2})]

    # Removed without a tick it wasn't bought; removed after one it was.
    change(ana, remove=["egg", "leek"])
    # Bought again, this time as Claude says it.
    change(ana, to_buy=[new("leek", 1, "piece")])
    answer = change(ana, bought=["leek", "candle"])
    assert answer["not_found"] == ["candle"] and ticked_off(ana) == {"leek"}
    with db.new_session() as s:
        long_ago = datetime.now(UTC) - groceries.JUST_BOUGHT
        s.execute(update(Grocery).where(Grocery.bought_at.is_not(None)).values(bought_at=long_ago))
        s.commit()
    change(ana, to_buy=[new("leek")])
    assert history(ben) == [("leek", {"piece": 2}), ("leek", {"piece": 1})]

    # It is the household's.
    move_out(ben)
    assert history(ben) == [] and len(history(ana)) == 2


def test_ticking_back_and_forth_in_one_go_is_bought_once(ana: User) -> None:
    item = change(ana, to_buy=[new("leek")])["items"][0]
    ticks = [
        {"id": item["id"], "version": item["version"], "ticked": ticked}
        for ticked in (True, False, True)
    ]
    ok(signed_in_client(ana).post(f"{URL}/ticks", json={"ticks": ticks}))
    assert history(ana) == [("leek", {})]


def test_late_ticks(ana: User, ben: User) -> None:
    live_together(ana, ben)
    change(ana, to_buy=[new("egg", 2, "piece"), new("milk"), new("oat"), new("pea")])
    seen = full(ben)

    # Bought and needed again since.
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
    assert "egg" in ticked_off(ana)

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
    assert ticked_off(ana) == {"leek"}


# --- whose they are -------------------------------------------------------------------------------


def test_every_member_has_the_same_groceries_and_nobody_else_does(
    ana: User, ben: User, cleo: User
) -> None:
    live_together(ana, ben)
    change(ana, to_buy=[new("rice"), new("egg")])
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
        nobody.get(f"{URL}/recipes/{some}", params={"servings": 1}),
        nobody.post(f"{URL}/recipes/{some}", json={"servings": 1}),
        nobody.get(f"{URL}/suggestions"),
    ):
        assert response.status_code == 401
    assert stored() == 0


def test_whoever_joins_uses_the_households_and_their_own_are_gone(ana: User, ben: User) -> None:
    change(ben, to_buy=[new("egg", 2, "piece"), new("tealight"), new("milk")])
    seen = full(ben)
    change(ana, to_buy=[new("egg", 6, "piece", note="brown"), new("leek")])
    before = full(ana)
    live_together(ana, ben)
    assert full(ben) == full(ana) == before
    assert stored() == 2
    tick(ben, "egg", seen=seen)  # from before he joined
    assert full(ana) == before


@pytest.mark.parametrize("way", ["leaves", "is removed"])
def test_leaving_leaves_the_groceries_and_starts_with_none(ana: User, ben: User, way: str) -> None:
    live_together(ana, ben)
    change(ana, to_buy=[new("rice"), new("pea")])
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
        assert ticked_off(ana) == {"a"}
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
    assert ticked_off(ana) == {"leek"} and full(ana)["leek"]["note"] == "thin"


def test_two_members_add_the_same_recipe_at_once(ana: User, ben: User) -> None:
    live_together(ana, ben)
    stew = make_recipe(ana, "stew", ingredients=[line("leek", 1, "piece")])
    path = f"/recipes/{stew.id}"
    for n in range(1, ROUNDS + 1):
        answers = at_once(*(sending(user, "POST", path, servings=2) for user in (ana, ben)))
        assert answers == [200, 200]
        assert to_buy(ana) == {"leek": f"{2 * n} piece"}


def test_a_change_while_joining_or_leaving_is_in_one_of_the_two(web: TestClient) -> None:
    for n in range(ROUNDS):
        a, b = (make_user(f"{name}{n}@example.com") for name in ("ana", "ben"))
        add_invitation(a, b.email)
        guest = signed_in_client(b)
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
