"""The pantry through the API: who can use it, changing items, and joining and leaving."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as StillWaiting
from datetime import UTC, datetime, timedelta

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

from cepi_api import db, households, pantry
from cepi_api.main import app
from cepi_api.models import Household, PantryItem, User

URL = "/api/pantry"


@pytest.fixture
def cleo() -> User:
    return make_user("cleo@example.com")


def change(user: User, *items: dict, remove: list[str] | None = None) -> dict:
    body = {"set": items, "remove": remove or []}
    response = signed_in_client(user).patch(URL, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def item(name: str, state: str = "in stock", place: str = "cupboard", note: str = "") -> dict:
    return {"name": name, "state": state, "place": place, "note": note}


def items(user: User) -> list[dict]:
    """The user's pantry, without the times."""
    found = signed_in_client(user).get(URL).json()["items"]
    return [{key: each[key] for key in ("name", "state", "place", "note")} for each in found]


def names(user: User) -> list[str]:
    return [each["name"] for each in items(user)]


def changed_at(user: User) -> dict[str, datetime]:
    found = signed_in_client(user).get(URL).json()["items"]
    return {each["name"]: datetime.fromisoformat(each["changed_at"]) for each in found}


def make_older(name: str, days: int) -> None:
    with db.new_session() as s:
        when = datetime.now(UTC) - timedelta(days=days)
        s.execute(update(PantryItem).where(PantryItem.name == name).values(changed_at=when))
        s.commit()


def stored() -> int:
    """Items in the database, whoever they belong to."""
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(PantryItem)) or 0


# --- items ----------------------------------------------------------------------------------------


def test_adding_changing_and_removing(ana: User) -> None:
    assert items(ana) == []
    change(ana, {"name": "rice", "place": "cupboard"}, item("egg", "low", "fridge", "6 left"))
    assert items(ana) == [item("egg", "low", "fridge", "6 left"), item("rice")]

    # Each change keeps what it doesn't name.
    change(ana, {"name": "egg", "state": "out"})
    change(ana, {"name": "egg", "place": "cupboard"})
    assert items(ana) == [item("egg", "out", "cupboard", "6 left"), item("rice")]
    change(ana, {"name": "egg", "note": ""})
    assert items(ana)[0] == item("egg", "out", "cupboard")

    answer = change(ana, remove=["egg"])
    assert [each["name"] for each in answer["items"]] == ["rice"]
    assert [each["name"] for each in answer["removed"]] == ["egg"]


def test_a_name_is_there_once_however_it_is_typed(ana: User) -> None:
    change(ana, item("jalapeño", "out", "fridge", "hot"))
    change(ana, {"name": "  JALAPEN\u0303O ", "state": "in stock", "place": "freezer"})
    assert items(ana) == [item("jalapeño", "in stock", "freezer", "hot")]
    change(ana, {"name": "Olive   Oil", "place": "cupboard"})
    assert change(ana, remove=["OLIVE oil"])["not_found"] == []
    assert names(ana) == ["jalapeño"]


def test_items_that_are_not_there_are_named_and_the_rest_is_done(ana: User) -> None:
    change(ana, item("rice"), item("salt"))
    answer = change(
        ana,
        {"name": "rice", "state": "low"},
        {"name": "saffron", "state": "out"},
        remove=["salt", "sugar"],
    )
    assert answer["not_found"] == ["sugar", "saffron"]
    assert items(ana) == [item("rice", "low")]


def test_when_an_item_was_changed_or_confirmed(ana: User) -> None:
    change(ana, item("rice"), item("spinach", place="fridge"))
    make_older("rice", 9)
    make_older("spinach", 9)
    change(ana, {"name": "spinach", "state": "in stock"})
    times = changed_at(ana)
    now = datetime.now(UTC)
    assert now - times["spinach"] < timedelta(minutes=1)
    assert now - times["rice"] > timedelta(days=8)


def test_undoing_a_removal(ana: User) -> None:
    client = signed_in_client(ana)
    change(ana, item("spinach", "low", "fridge", "washed"))
    make_older("spinach", 5)
    before = client.get(URL).json()
    [removed] = change(ana, remove=["spinach"])["removed"]
    assert client.post(f"{URL}/restore", json=removed).json() == before

    # Someone added it again in the meantime: theirs stays.
    change(ana, item("spinach", place="freezer"))
    assert client.post(f"{URL}/restore", json=removed).status_code == 200
    assert items(ana) == [item("spinach", place="freezer")]

    future = removed | {"name": "leek", "changed_at": "2999-01-01T00:00:00Z"}
    client.post(f"{URL}/restore", json=future)
    assert changed_at(ana)["leek"] <= datetime.now(UTC)


@pytest.mark.parametrize(
    "body",
    [
        {"set": [{"name": "  ", "place": "fridge"}]},
        {"set": [{"name": "x" * 101, "place": "fridge"}]},
        {"set": [{"name": "nul\x00", "place": "fridge"}]},
        {"set": [item("egg", note="x" * 101)]},
        {"set": [item("egg", state="plenty")]},
        {"set": [item("egg", place="garage")]},
        {"set": [item("egg"), item("Egg")]},
        {"set": [item("egg")], "remove": ["egg"]},
        {"set": [item("egg") | {"amount": 2}]},
    ],
)
def test_a_change_with_something_wrong_changes_nothing(ana: User, body: dict) -> None:
    change(ana, item("rice"))
    body = {"set": [item("salt"), *body["set"]], "remove": ["rice", *body.get("remove", [])]}
    assert signed_in_client(ana).patch(URL, json=body).status_code == 422
    assert names(ana) == ["rice"]


def test_a_pantry_has_a_limit(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pantry, "MAX_ITEMS", 3)
    client = signed_in_client(ana)
    change(ana, item("a"), item("b"), item("c"))

    body = {"set": [item("a", "out"), item("d")]}
    refused = client.patch(URL, json=body)
    assert refused.status_code == 422
    assert "at most 3 items" in refused.json()["detail"]
    assert items(ana)[0] == item("a")

    # Room that the same call makes counts, and what is there can always change.
    [removed] = change(ana, item("d"), remove=["c"])["removed"]
    change(ana, item("a", "out"))
    assert client.post(f"{URL}/restore", json=removed).status_code == 422
    assert names(ana) == ["a", "b", "d"]


def test_suggestions_are_the_households_names(ana: User, ben: User, cleo: User) -> None:
    make_recipe(ana, "toast", ingredients=[{"item": "bread"}, {"item": "butter"}])
    make_recipe(ben, "soup", ingredients=[{"item": "leek"}])
    make_recipe(cleo, "tart", ingredients=[{"item": "plum"}])
    change(cleo, item("cream"))
    live_together(ana, ben)
    change(ben, item("butter"), item("apple"))
    suggested = signed_in_client(ana).get(f"{URL}/suggestions").json()
    assert suggested == ["apple", "bread", "butter", "leek"]


# --- whose it is ----------------------------------------------------------------------------------


def test_every_member_has_the_same_pantry_and_nobody_else_does(
    ana: User, ben: User, cleo: User
) -> None:
    live_together(ana, ben)
    change(ana, item("rice"), item("egg"))
    change(ben, {"name": "rice", "state": "low"}, remove=["egg"])
    assert items(ana) == items(ben) == [item("rice", "low")]

    answer = change(cleo, {"name": "rice", "state": "out"}, remove=["egg"])
    assert answer["not_found"] == ["egg", "rice"]
    assert items(cleo) == []
    assert items(ana) == [item("rice", "low")]


def test_pantry_routes_need_a_session() -> None:
    nobody = TestClient(app)
    for response in (
        nobody.get(URL),
        nobody.patch(URL, json={"set": [item("rice")]}),
        nobody.post(f"{URL}/restore", json=item("rice") | {"changed_at": "2026-01-01T00:00:00Z"}),
        nobody.get(f"{URL}/suggestions"),
    ):
        assert response.status_code == 401
    assert stored() == 0


def test_joining_brings_the_pantry_along_and_the_households_items_win(ana: User, ben: User) -> None:
    change(ana, item("rice", "low", "cupboard", "brown"), item("egg", place="fridge"))
    change(ben, item("rice", "in stock", "fridge", "cooked"), item("pea", place="freezer"))
    make_older("pea", 20)
    live_together(ana, ben)
    expected = [
        item("egg", place="fridge"),
        item("pea", place="freezer"),
        item("rice", "low", "cupboard", "brown"),
    ]
    assert items(ana) == items(ben) == expected
    assert datetime.now(UTC) - changed_at(ana)["pea"] > timedelta(days=19)
    assert stored() == 3


def test_joining_never_fails_because_of_the_limit(
    ana: User, ben: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pantry, "MAX_ITEMS", 2)
    change(ana, item("a"), item("b"))
    change(ben, item("c"), item("d"))
    live_together(ana, ben)
    assert names(ana) == ["a", "b", "c", "d"]
    change(ben, item("a", "out"))
    body = {"set": [item("e")]}
    assert signed_in_client(ben).patch(URL, json=body).status_code == 422


@pytest.mark.parametrize("way", ["leaves", "is removed"])
def test_leaving_leaves_the_pantry_and_starts_an_empty_one(ana: User, ben: User, way: str) -> None:
    change(ben, item("pea"))
    live_together(ana, ben)
    change(ana, item("rice"))
    move_out(ben, removed_by=None if way == "leaves" else ana)

    assert items(ben) == []
    assert names(ana) == ["pea", "rice"]
    assert change(ben, {"name": "rice", "state": "out"})["not_found"] == ["rice"]
    change(ben, item("egg"))
    assert names(ben) == ["egg"]
    assert items(ana) == [item("pea"), item("rice")]


# --- at the same time -----------------------------------------------------------------------------

ROUNDS = 8


def changing(user: User, *changes: dict, remove: list[str] | None = None) -> Callable[[], int]:
    client = signed_in_client(user)
    body = {"set": changes, "remove": remove or []}
    return lambda: client.patch(URL, json=body).status_code


def test_two_members_add_the_same_item_at_once(ana: User, ben: User) -> None:
    live_together(ana, ben)
    for n in range(ROUNDS):
        answers = at_once(
            changing(ana, item(f"egg {n}"), item(f"rice {n}")),
            changing(ben, item(f"rice {n}"), item(f"egg {n}")),
        )
        assert answers == [200, 200]
        assert len(names(ana)) == stored() == 2 * (n + 1)


def test_changes_to_different_items_at_once_all_stay(ana: User, ben: User) -> None:
    live_together(ana, ben)
    for _ in range(ROUNDS):
        change(ana, item("a"), item("b"), item("c"), item("d"))
        at_once(
            changing(ana, {"name": "a", "state": "low"}),
            changing(ben, {"name": "b", "note": "two"}),
            changing(ana, remove=["c"]),
            changing(ben, {"name": "d", "place": "freezer"}),
        )
        assert items(ana) == [item("a", "low"), item("b", note="two"), item("d", place="freezer")]


def test_the_limit_holds_when_two_add_at_once(
    ana: User, ben: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pantry, "MAX_ITEMS", 1)
    live_together(ana, ben)
    for _ in range(ROUNDS):
        assert sorted(at_once(changing(ana, item("a")), changing(ben, item("b")))) == [200, 422]
        change(ana, remove=["a", "b"])


def test_a_change_while_joining_or_leaving_is_never_lost() -> None:
    for n in range(ROUNDS):
        a, b = (make_user(f"{name}{n}@example.com") for name in ("ana", "ben"))
        host, guest = signed_in_client(a), signed_in_client(b)
        host.post("/api/household/invitations", json={"email": b.email})
        [invitation] = guest.get("/api/invitations").json()

        def accept(client=guest, id=invitation["id"]) -> int:
            return client.post(f"/api/invitations/{id}/accept", json={"today": TODAY}).status_code

        assert at_once(accept, changing(b, item("pea"))) == [200, 200]
        # Added before or after, it is in the household Ben is in now.
        assert names(a) == names(b) == ["pea"]

        def leave(client=guest, id=b.id) -> int:
            return client.delete(f"/api/household/members/{id}").status_code

        assert at_once(leave, changing(b, item("egg"))) == [200, 200]
        # Either in time for the household, or into his own; never both or neither.
        assert (names(a), names(b)) in ((["egg", "pea"], []), (["pea"], ["egg"]))


def test_a_change_waits_for_someone_who_is_leaving(ana: User, ben: User) -> None:
    """The same, with the change arriving for certain in the middle of it."""
    live_together(ana, ben)
    with ThreadPoolExecutor(1) as pool, db.new_session() as s:
        leaving = s.get_one(User, ben.id)
        households._lock(s, leaving)
        leaving.household = Household()
        s.flush()
        answer = pool.submit(changing(ben, item("egg")))
        with pytest.raises(StillWaiting):
            answer.result(timeout=0.5)
        s.commit()
        assert answer.result(timeout=10) == 200
    assert (names(ana), names(ben)) == ([], ["egg"])
