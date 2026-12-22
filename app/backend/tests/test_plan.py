"""The meal plan through the API: who can use it, changing meals, and joining and leaving."""

import uuid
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

from cepi_api import db, households, plan
from cepi_api.main import app
from cepi_api.models import Household, PlannedMeal, Recipe, User

URL = "/api/plan"
MONDAY, TUESDAY, SUNDAY = "2026-12-21", "2026-12-22", "2026-12-27"
VALUES = {"calories": 520, "protein": 31.5, "carbs": 60, "fat": 4.2}


@pytest.fixture
def cleo() -> User:
    return make_user("cleo@example.com")


def change(user: User, **body: list) -> dict:
    response = signed_in_client(user).patch(URL, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def refused(user: User, **body: list) -> str | list:
    response = signed_in_client(user).patch(URL, json=body)
    assert response.status_code == 422, response.text
    return response.json()["detail"]


def add(user: User, day: str, what: str | Recipe, **more) -> str:
    """Plans one meal; returns its id."""
    kind = {"text": what} if isinstance(what, str) else {"recipe_id": str(what.id)}
    [meal] = change(user, add=[{"day": day, **kind, **more}])["added"]
    return meal["id"]


def days_of(user: User, first: str = MONDAY, last: str = SUNDAY) -> list[dict]:
    response = signed_in_client(user).get(URL, params={"first": first, "last": last})
    assert response.status_code == 200, response.text
    return response.json()["days"]


def meals(user: User) -> list[dict]:
    return [meal for day in days_of(user) for meal in day["meals"]]


def titles(user: User) -> list[tuple[str, str]]:
    """The week, as (day of the month, title)."""
    return [(meal["day"][-2:], meal["title"]) for meal in meals(user)]


def stored() -> int:
    """Meals in the database, whoever they belong to, removed ones included."""
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(PlannedMeal)) or 0


def share(owner: User, recipe: Recipe, email: str) -> None:
    url = f"/api/recipes/{recipe.id}/sharing/people"
    assert signed_in_client(owner).post(url, json={"email": email}).status_code == 200


# --- meals ----------------------------------------------------------------------------------------


def test_a_week_with_recipes_leftovers_and_texts(ana: User) -> None:
    assert [(day["day"], day["meals"]) for day in days_of(ana)] == [
        (f"2026-12-{day}", []) for day in range(21, 28)
    ]
    stew = make_recipe(ana, "stew", nutrition=VALUES)
    toast = make_recipe(ana, "toast")
    cooked = add(ana, MONDAY, stew, label="dinner", servings=6)
    again = add(ana, SUNDAY, stew, leftovers=True)
    usual = add(ana, SUNDAY, toast, label="snack")
    out = add(ana, SUNDAY, "  eating out ", label="lunch")
    add(ana, "2026-12-28", "next week")

    recipe = {
        "id": str(stew.id),
        "address": stew.address,
        "nutrition": VALUES | {"outdated": False},
    }
    common = {"title": "Stew", "from_recipe": True, "recipe": recipe}
    assert meals(ana) == [
        {
            "id": cooked,
            "day": MONDAY,
            "label": "dinner",
            "servings": 6,
            "leftovers": False,
            **common,
        },
        {
            "id": out,
            "day": SUNDAY,
            "label": "lunch",
            "title": "eating out",
            "from_recipe": False,
            "recipe": None,
            "servings": None,
            "leftovers": False,
        },
        {
            "id": usual,
            "day": SUNDAY,
            "label": "snack",
            "title": "Toast",
            "from_recipe": True,
            "recipe": {"id": str(toast.id), "address": toast.address, "nutrition": None},
            "servings": 2,  # what the recipe makes
            "leftovers": False,
        },
        {
            "id": again,
            "day": SUNDAY,
            "label": None,
            "servings": None,
            "leftovers": True,
            **common,
        },
    ]


def test_a_day_is_ordered_by_label_then_as_added(ana: User) -> None:
    named = [("e", None), ("d", "snack"), ("b", "dinner"), ("c", "dinner"), ("a", "breakfast")]
    change(ana, add=[{"day": MONDAY, "text": text, "label": label} for text, label in named])
    add(ana, MONDAY, "ab", label="lunch")
    add(ana, MONDAY, "cc", label="dinner")
    assert [title for _, title in titles(ana)] == ["a", "ab", "b", "c", "cc", "d", "e"]


def test_changing_moving_and_removing_leave_the_rest_alone(ana: User) -> None:
    stew = make_recipe(ana, "stew")
    first = add(ana, MONDAY, stew, label="dinner", servings=4)
    second = add(ana, TUESDAY, "soup", label="lunch")
    third = add(ana, TUESDAY, "salad")
    gone = str(uuid.uuid4())

    answer = change(
        ana,
        add=[{"day": MONDAY, "text": "eating out"}],
        change=[{"id": first, "day": TUESDAY}, {"id": gone, "day": MONDAY}],
        remove=[third, str(uuid.UUID(int=1))],
    )
    assert [meal["title"] for meal in answer["added"]] == ["eating out"]
    assert [(m["title"], m["day"], m["servings"]) for m in answer["changed"]] == [
        ("Stew", TUESDAY, 4)
    ]
    assert [meal["title"] for meal in answer["removed"]] == ["salad"]
    assert answer["not_found"] == [gone, str(uuid.UUID(int=1))]
    assert titles(ana) == [("21", "eating out"), ("22", "soup"), ("22", "Stew")]

    change(ana, change=[{"id": second, "label": "none"}, {"id": first, "label": "breakfast"}])
    assert [(m["title"], m["label"]) for m in meals(ana)[1:]] == [
        ("Stew", "breakfast"),
        ("soup", None),
    ]


def test_what_a_meal_is_can_change(ana: User) -> None:
    stew, pie = make_recipe(ana, "stew"), make_recipe(ana, "pie")
    id = add(ana, MONDAY, "something", label="dinner")

    def after(**fields) -> tuple:
        [meal] = change(ana, change=[{"id": id, **fields}])["changed"]
        assert (meal["day"], meal["label"]) == (MONDAY, "dinner")
        return meal["title"], meal["recipe"] is not None, meal["servings"], meal["leftovers"]

    assert after(recipe_id=str(stew.id)) == ("Stew", True, 2, False)
    assert after(servings=5) == ("Stew", True, 5, False)
    assert after(recipe_id=str(pie.id)) == ("Pie", True, 5, False)
    assert after(leftovers=True) == ("Pie", True, None, True)
    assert after(recipe_id=str(stew.id)) == ("Stew", True, None, True)
    assert after(leftovers=False) == ("Stew", True, 2, False)
    assert after(leftovers=False, servings=3) == ("Stew", True, 3, False)
    assert after(text="eating out") == ("eating out", False, None, False)


@pytest.mark.parametrize(
    "meal",
    [
        {},
        {"text": "  "},
        {"text": "x" * 201},
        {"text": "nul\x00"},
        {"text": "soup", "servings": 2},
        {"text": "soup", "leftovers": True},
        {"text": "soup", "recipe_id": str(uuid.uuid4())},
        {"text": "soup", "label": "brunch"},
        {"text": "soup", "day": "2026-02-30"},
        {"text": "soup", "day": "1999-12-31"},
        {"text": "soup", "note": "x"},
        {"recipe_id": str(uuid.uuid4())},
        {"recipe_id": "stew"},
    ],
)
def test_a_change_with_something_wrong_changes_nothing(ana: User, meal: dict) -> None:
    kept = add(ana, MONDAY, "kept")
    good = {"day": MONDAY, "text": "good"}
    refused(ana, add=[good, {"day": MONDAY, **meal}], remove=[kept])
    assert titles(ana) == [("21", "kept")]


def test_servings_only_go_with_a_recipe_that_is_cooked(ana: User) -> None:
    stew = make_recipe(ana, "stew")
    soup, again = add(ana, MONDAY, "soup"), add(ana, TUESDAY, stew, leftovers=True)
    before = meals(ana)
    recipe_id = str(stew.id)
    for servings in (0, 101, 1.5, "2"):
        refused(ana, add=[{"day": MONDAY, "recipe_id": recipe_id, "servings": servings}])
    refused(ana, add=[{"day": MONDAY, "recipe_id": recipe_id, "servings": 2, "leftovers": True}])
    assert "Only a meal from a recipe" in refused(ana, change=[{"id": soup, "servings": 2}])
    assert "Only a meal from a recipe" in refused(ana, change=[{"id": soup, "leftovers": True}])
    assert "planned as leftovers" in refused(ana, change=[{"id": again, "servings": 2}])
    twice = refused(ana, change=[{"id": soup, "day": SUNDAY}], remove=[soup])
    assert "only once" in twice[0]["msg"]
    assert meals(ana) == before


def test_removing_can_be_undone_for_a_while(ana: User, ben: User) -> None:
    client = signed_in_client(ana)
    stew = make_recipe(ana, "stew")
    add(ana, MONDAY, "first", label="dinner")
    id = add(ana, MONDAY, stew, label="dinner", servings=3)
    add(ana, MONDAY, "last", label="dinner")
    before = meals(ana)
    [removed] = change(ana, remove=[id])["removed"]
    assert removed == before[1]
    assert titles(ana) == [("21", "first"), ("21", "last")]
    # It is gone for every other change.
    assert change(ana, change=[{"id": id, "day": SUNDAY}])["not_found"] == [id]
    assert change(ana, remove=[id])["not_found"] == [id]

    url = f"{URL}/{id}/restore"
    assert signed_in_client(ben).post(url).status_code == 422
    for _ in range(2):  # the second time it is there already
        assert client.post(url).status_code == 204
        assert meals(ana) == before

    change(ana, remove=[id])
    with db.new_session() as s:
        old = datetime.now(UTC) - plan.KEEP_REMOVED - timedelta(minutes=1)
        s.execute(update(PlannedMeal).where(PlannedMeal.id == uuid.UUID(id)).values(removed_at=old))
        s.commit()
    add(ana, TUESDAY, "soup")
    assert stored() == 3
    late = client.post(url)
    assert (late.status_code, "can't be brought back" in late.json()["detail"]) == (422, True)


def test_a_day_has_a_limit(ana: User, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(plan, "MAX_MEALS_PER_DAY", 2)
    a, b = add(ana, MONDAY, "a"), add(ana, MONDAY, "b")
    c = add(ana, TUESDAY, "c")
    assert "at most 2 meals, and 2026-12-21" in refused(ana, add=[{"day": MONDAY, "text": "d"}])
    refused(ana, change=[{"id": c, "day": MONDAY}])
    # Room that the same call makes counts, and what is there can always change.
    change(ana, change=[{"id": a, "text": "A", "day": MONDAY}])
    change(ana, change=[{"id": c, "day": MONDAY}, {"id": b, "day": TUESDAY}])
    change(ana, add=[{"day": MONDAY, "text": "d"}], remove=[a])
    assert titles(ana) == [("21", "c"), ("21", "d"), ("22", "b")]
    assert signed_in_client(ana).post(f"{URL}/{a}/restore").status_code == 422
    assert len(meals(ana)) == 3


def test_how_much_can_be_read_at_once(ana: User) -> None:
    assert len(days_of(ana, MONDAY, "2027-01-03")) == 14
    client = signed_in_client(ana)
    for first, last in ((MONDAY, "2027-01-04"), (SUNDAY, MONDAY), ("today", SUNDAY)):
        response = client.get(URL, params={"first": first, "last": last})
        assert response.status_code == 422


# --- recipes --------------------------------------------------------------------------------------


def test_only_recipes_of_the_household_can_be_planned(ana: User, ben: User, cleo: User) -> None:
    live_together(ana, ben)
    bens, cleos = make_recipe(ben, "stew"), make_recipe(cleo, "pie")
    share(cleo, cleos, ana.email)
    id = add(ana, MONDAY, bens)
    for body in (
        {"add": [{"day": MONDAY, "recipe_id": str(cleos.id)}]},
        {"change": [{"id": id, "recipe_id": str(cleos.id)}]},
        {"add": [{"day": MONDAY, "recipe_id": str(uuid.uuid4())}]},
    ):
        assert "save a copy first" in refused(ana, **body)
    assert titles(ana) == [("21", "Stew")]

    copy = signed_in_client(ana).post(f"/api/recipes/{cleos.id}/copy").json()
    change(ana, add=[{"day": MONDAY, "recipe_id": copy["id"]}])
    assert titles(ben) == [("21", "Stew"), ("21", "Pie")]


def test_a_meal_stays_when_its_recipe_is_deleted(ana: User) -> None:
    stew = make_recipe(ana, "stew", nutrition=VALUES)
    id = add(ana, MONDAY, stew, label="dinner", servings=4)
    again = add(ana, TUESDAY, stew, leftovers=True)
    with db.new_session() as s:
        s.get_one(Recipe, stew.id).title = "Better Stew"
        s.commit()
    assert titles(ana) == [("21", "Better Stew"), ("22", "Better Stew")]

    assert signed_in_client(ana).delete(f"/api/recipes/{stew.id}").status_code == 204

    assert titles(ana) == [("21", "Stew"), ("22", "Stew")]
    assert all(meal["from_recipe"] and meal["recipe"] is None for meal in meals(ana))
    # It can still move and change, and become something else.
    change(ana, change=[{"id": id, "day": SUNDAY, "servings": 2}])
    assert "how many servings" in refused(ana, change=[{"id": again, "leftovers": False}])
    change(ana, change=[{"id": again, "text": "Soup"}])
    assert titles(ana) == [("22", "Soup"), ("27", "Stew")]


def test_a_recipe_of_someone_who_left_is_only_a_title(ana: User, ben: User) -> None:
    live_together(ana, ben)
    stew = make_recipe(ben, "stew", nutrition=VALUES)
    id = add(ana, MONDAY, stew, servings=4)
    move_out(ben)
    with db.new_session() as s:
        s.get_one(Recipe, stew.id).title = "Secret Stew"
        s.commit()
    [meal] = meals(ana)
    assert (meal["title"], meal["from_recipe"], meal["recipe"]) == ("Stew", True, None)
    refused(ana, add=[{"day": MONDAY, "recipe_id": str(stew.id)}])
    change(ana, change=[{"id": id, "day": TUESDAY}])

    # Being in a plan gives no access, but sharing does.
    assert signed_in_client(ana).get(f"/api/recipes/{stew.address}").status_code == 404
    share(ben, stew, ana.email)
    [meal] = meals(ana)
    assert (meal["title"], meal["recipe"]["id"]) == ("Secret Stew", str(stew.id))


# --- logging --------------------------------------------------------------------------------------


def test_everyone_logs_their_own_portion_and_nobody_sees_it(ana: User, ben: User) -> None:
    live_together(ana, ben)
    stew = make_recipe(ana, "stew", nutrition=VALUES)
    add(ana, MONDAY, stew, servings=4)
    add(ana, TUESDAY, stew, leftovers=True)
    before = days_of(ana)
    client = signed_in_client(ben)
    for meal in meals(ben):
        entry = {"day": meal["day"], "recipe_id": meal["recipe"]["id"], "servings": 1.5}
        assert client.post("/api/log", json=entry).status_code == 201
    [logged] = client.get("/api/log", params={"day": TUESDAY}).json()["entries"]
    assert (logged["name"], logged["nutrition"]["calories"]) == ("Stew", 780)
    assert days_of(ana) == days_of(ben) == before
    theirs = signed_in_client(ana).get("/api/log", params={"day": TUESDAY}).json()
    assert theirs["entries"] == [] and all(day["total"] is None for day in theirs["week"])


# --- whose it is ----------------------------------------------------------------------------------


def test_every_member_has_the_same_plan_and_nobody_else_does(
    ana: User, ben: User, cleo: User
) -> None:
    live_together(ana, ben)
    soup, salad = add(ana, MONDAY, "soup"), add(ana, MONDAY, "salad")
    change(ben, change=[{"id": soup, "day": TUESDAY}], remove=[salad])
    assert titles(ana) == titles(ben) == [("22", "soup")]

    answer = change(cleo, change=[{"id": soup, "text": "mine"}], remove=[salad])
    assert answer == {"added": [], "changed": [], "removed": [], "not_found": [soup, salad]}
    assert signed_in_client(cleo).post(f"{URL}/{salad}/restore").status_code == 422
    assert titles(cleo) == []
    assert titles(ana) == [("22", "soup")]


def test_plan_routes_need_a_session() -> None:
    nobody = TestClient(app)
    for response in (
        nobody.get(URL, params={"first": MONDAY, "last": SUNDAY}),
        nobody.patch(URL, json={"add": [{"day": MONDAY, "text": "soup"}]}),
        nobody.post(f"{URL}/{uuid.uuid4()}/restore"),
    ):
        assert response.status_code == 401
    assert stored() == 0


def test_joining_brings_the_meals_from_that_day_on_along(
    ana: User, ben: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(plan, "MAX_MEALS_PER_DAY", 1)
    pie = make_recipe(ben, "pie")
    add(ana, MONDAY, "ana's old")
    add(ana, TODAY, "ana's")
    add(ben, MONDAY, "ben's old")
    removed = add(ben, SUNDAY, "removed")
    change(ben, remove=[removed])
    add(ben, TODAY, pie, servings=3)
    add(ben, "2026-12-26", "ben's later")

    live_together(ana, ben)  # on TODAY, and never refused because of the limit

    expected = [("21", "ana's old"), ("22", "ana's"), ("22", "Pie"), ("26", "ben's later")]
    assert titles(ana) == titles(ben) == expected
    assert meals(ana)[2]["recipe"]["id"] == str(pie.id)
    assert stored() == 4
    refused(ana, add=[{"day": TODAY, "text": "more"}])
    change(ana, change=[{"id": meals(ana)[1]["id"], "text": "changed"}])


def test_accepting_needs_the_persons_date(ana: User, ben: User) -> None:
    signed_in_client(ana).post("/api/household/invitations", json={"email": ben.email})
    client = signed_in_client(ben)
    [invitation] = client.get("/api/invitations").json()
    url = f"/api/invitations/{invitation['id']}/accept"
    for body in (None, {}, {"today": "soon"}):
        assert client.post(url, json=body).status_code == 422
    assert client.get("/api/invitations").json() == [invitation]


@pytest.mark.parametrize("way", ["leaves", "is removed"])
def test_leaving_leaves_the_plan_and_starts_an_empty_one(ana: User, ben: User, way: str) -> None:
    pie = add(ben, SUNDAY, "pie")
    live_together(ana, ben)
    soup = add(ana, MONDAY, "soup")
    move_out(ben, removed_by=None if way == "leaves" else ana)

    assert titles(ben) == []
    assert titles(ana) == [("21", "soup"), ("27", "pie")]
    assert change(ben, change=[{"id": soup, "text": "x"}], remove=[pie])["not_found"] == [soup, pie]
    add(ben, MONDAY, "alone")
    assert titles(ben) == [("21", "alone")]
    assert titles(ana) == [("21", "soup"), ("27", "pie")]


# --- at the same time -----------------------------------------------------------------------------

ROUNDS = 8


def changing(user: User, **body: list) -> Callable[[], int]:
    client = signed_in_client(user)
    return lambda: client.patch(URL, json=body).status_code


def test_changes_to_different_meals_at_once_all_stay(ana: User, ben: User) -> None:
    live_together(ana, ben)
    for _ in range(ROUNDS):
        a, b, c, d = (add(ana, MONDAY, text) for text in "abcd")
        answers = at_once(
            changing(ana, change=[{"id": a, "day": TUESDAY}]),
            changing(ben, change=[{"id": b, "text": "B"}]),
            changing(ana, remove=[c]),
            changing(ben, change=[{"id": d, "label": "lunch"}], add=[{"day": SUNDAY, "text": "e"}]),
        )
        assert answers == [200] * 4
        assert titles(ana) == [("21", "d"), ("21", "B"), ("22", "a"), ("27", "e")]
        change(ana, remove=[meal["id"] for meal in meals(ana)])


def test_changes_to_the_same_meal_at_once_the_last_one_wins(ana: User, ben: User) -> None:
    live_together(ana, ben)
    id = add(ana, MONDAY, "soup")
    for n in range(ROUNDS):
        answers = at_once(
            changing(ana, change=[{"id": id, "text": f"a{n}"}]),
            changing(ben, change=[{"id": id, "text": f"b{n}"}]),
        )
        assert answers == [200, 200]
        assert titles(ana) in ([("21", f"a{n}")], [("21", f"b{n}")])


def test_the_limit_holds_when_two_add_at_once(
    ana: User, ben: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(plan, "MAX_MEALS_PER_DAY", 1)
    live_together(ana, ben)
    for _ in range(ROUNDS):
        new = [{"day": MONDAY, "text": "soup"}]
        assert sorted(at_once(changing(ana, add=new), changing(ben, add=new))) == [200, 422]
        change(ana, remove=[meals(ana)[0]["id"]])


def test_planning_a_recipe_while_it_is_deleted(ana: User, ben: User) -> None:
    live_together(ana, ben)
    for n in range(ROUNDS):
        stew = make_recipe(ana, f"stew-{n}")
        id = add(ana, MONDAY, stew)
        owner = signed_in_client(ana)

        def delete(client=owner, id=stew.id) -> int:
            return client.delete(f"/api/recipes/{id}").status_code

        deleted, planned = at_once(
            delete,
            changing(
                ben,
                change=[{"id": id, "day": TUESDAY}],
                add=[{"day": TUESDAY, "recipe_id": str(stew.id)}],
            ),
        )
        assert (deleted, planned) in ((204, 200), (204, 422))
        assert len(meals(ana)) == (2 if planned == 200 else 1)
        assert all(meal["recipe"] is None for meal in meals(ana))
        change(ana, remove=[meal["id"] for meal in meals(ana)])


def test_a_change_while_joining_or_leaving_is_never_lost() -> None:
    for n in range(ROUNDS):
        a, b = (make_user(f"{name}{n}@example.com") for name in ("ana", "ben"))
        host, guest = signed_in_client(a), signed_in_client(b)
        host.post("/api/household/invitations", json={"email": b.email})
        [invitation] = guest.get("/api/invitations").json()

        def accept(client=guest, id=invitation["id"]) -> int:
            url = f"/api/invitations/{id}/accept"
            return client.post(url, json={"today": TODAY}).status_code

        pie = [{"day": SUNDAY, "text": "pie"}]
        assert at_once(accept, changing(b, add=pie)) == [200, 200]
        # Added before or after, it is in the household Ben is in now.
        assert titles(a) == titles(b) == [("27", "pie")]

        def leave(client=guest, id=b.id) -> int:
            return client.delete(f"/api/household/members/{id}").status_code

        assert at_once(leave, changing(b, add=[{"day": MONDAY, "text": "egg"}])) == [200, 200]
        # Either in time for the household, or into his own; never both or neither.
        assert (titles(a), titles(b)) in (
            ([("21", "egg"), ("27", "pie")], []),
            ([("27", "pie")], [("21", "egg")]),
        )


def test_a_change_waits_for_someone_who_is_leaving(ana: User, ben: User) -> None:
    """The same, with the change arriving for certain in the middle of it."""
    live_together(ana, ben)
    with ThreadPoolExecutor(1) as pool, db.new_session() as s:
        leaving = s.get_one(User, ben.id)
        households._lock(s, leaving)
        leaving.household = Household()
        s.flush()
        answer = pool.submit(changing(ben, add=[{"day": MONDAY, "text": "egg"}]))
        with pytest.raises(StillWaiting):
            answer.result(timeout=0.5)
        s.commit()
        assert answer.result(timeout=10) == 200
    assert (titles(ana), titles(ben)) == ([], [("21", "egg")])
