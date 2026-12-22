"""The food log and the targets through the API: private to one person."""

import logging
import uuid

import pytest
from fastapi.testclient import TestClient
from helpers import live_together, make_recipe, move_out, signed_in_client
from sqlalchemy import delete, func, select

from cepi_api import db
from cepi_api.main import app
from cepi_api.models import LogEntry, NutritionTargets, Recipe, User

PER_SERVING = {"calories": 520, "protein": 31.5, "carbs": 60, "fat": 12}
UNKNOWN = dict.fromkeys(PER_SERVING)
DAY = "2026-12-22"


@pytest.fixture
def client(ana: User) -> TestClient:
    return signed_in_client(ana)


def add(client: TestClient, name: str | None = None, *, day: str = DAY, **rest) -> dict:
    """With numbers instead of `nutrition`: `calories=100`."""
    values = {key: rest.pop(key) for key in PER_SERVING if key in rest}
    body = {"day": day, "name": name, "nutrition": values or None} | rest
    response = client.post("/api/log", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def page(client: TestClient, day: str = DAY) -> dict:
    response = client.get("/api/log", params={"day": day})
    assert response.status_code == 200, response.text
    return response.json()


def share(client: TestClient, recipe: Recipe, email: str) -> dict:
    url = f"/api/recipes/{recipe.id}/sharing/people"
    return client.post(url, json={"email": email}).json()["people"][0]


# --- adding ---------------------------------------------------------------------------------------


def test_logging_servings_of_a_recipe(ana: User, client: TestClient) -> None:
    stew = make_recipe(ana, "stew", nutrition=PER_SERVING)
    entry = add(client, recipe_id=str(stew.id), servings=1.5, day="2025-01-31")
    assert entry == {
        "id": entry["id"],
        "day": "2025-01-31",
        "name": "Stew",
        "nutrition": {"calories": 780, "protein": 47.2, "carbs": 90, "fat": 18},
        "servings": 1.5,
        "recipe": {"id": str(stew.id), "address": stew.address},
    }
    assert page(client, "2025-01-31")["entries"] == [entry]
    assert page(client)["entries"] == []


def test_logging_by_hand_needs_one_value(client: TestClient) -> None:
    entry = add(client, " Burek ", calories=600)
    assert entry["name"] == "Burek"
    assert entry["nutrition"] == UNKNOWN | {"calories": 600}
    assert (entry["servings"], entry["recipe"]) == (None, None)

    def refused(**body) -> object:
        response = client.post("/api/log", json={"day": DAY} | body)
        assert response.status_code == 422
        detail = response.json()["detail"]
        return detail if isinstance(detail, str) else [(e["loc"][1:], e["type"]) for e in detail]

    assert refused(name="Burek", nutrition={}) == [(["nutrition"], "nothing_known")]
    assert "needs a name" in refused(name="Burek")
    assert "needs a name" in refused(nutrition={"fat": 1})
    assert "only for an entry from a recipe" in refused(
        name="Burek", nutrition={"fat": 1}, servings=1
    )
    assert refused(name=" ", nutrition={"fat": -1}) == [
        (["name"], "string_too_short"),
        (["nutrition", "fat"], "greater_than_equal"),
    ]
    assert refused(name="x", nutrition={"fat": 1}, day="1999-12-31")[0][0] == ["day"]


def test_only_a_readable_recipe_with_nutrition_can_be_logged(ana, ben, client) -> None:
    plain = make_recipe(ana, "plain")
    theirs = make_recipe(ben, "theirs", nutrition=PER_SERVING)

    def status(recipe_id: object, servings: object = 1) -> int:
        body = {"day": DAY, "recipe_id": str(recipe_id), "servings": servings}
        return client.post("/api/log", json=body).status_code

    assert status(plain.id) == 422
    assert (status(theirs.id), status(uuid.uuid4())) == (404, 404)
    share(signed_in_client(ben), theirs, "ana@example.com")
    assert status(theirs.id) == 201
    assert [status(theirs.id, wrong) for wrong in (0, -1, 21, None)] == [422] * 4


# --- entries keep their numbers -------------------------------------------------------------------


def test_an_entry_stays_when_its_recipe_changes_or_goes(ana: User, client: TestClient) -> None:
    stew = make_recipe(ana, "stew", nutrition=PER_SERVING)
    entry = add(client, recipe_id=str(stew.id), servings=1)
    changed = {
        "title": "Chili",
        "servings": 1,
        "prep_minutes": 0,
        "cook_minutes": 0,
        "ingredients": [{"item": "bean"}],
        "instructions": ["Cook."],
        "nutrition": {"calories": 1, "protein": 1, "carbs": 1, "fat": 1},
    }
    assert client.put(f"/api/recipes/{stew.id}", json=changed).status_code == 200
    [now] = page(client)["entries"]
    assert now["recipe"]["address"] == f"chili-{stew.code}"
    assert now | {"recipe": None} == entry | {"recipe": None}

    assert client.delete(f"/api/recipes/{stew.id}").status_code == 204
    assert page(client)["entries"] == [entry | {"recipe": None}]


def test_the_link_goes_when_the_recipe_is_no_longer_shared(ana, ben, client) -> None:
    stew = make_recipe(ben, "stew", nutrition=PER_SERVING)
    bens = signed_in_client(ben)
    person = share(bens, stew, "ana@example.com")
    entry = add(client, recipe_id=str(stew.id), servings=1)
    assert entry["recipe"]["address"] == stew.address

    bens.delete(f"/api/recipes/{stew.id}/sharing/people/{person['id']}")

    assert page(client)["entries"] == [entry | {"recipe": None}]
    assert client.get("/api/log/recent").json() == [entry | {"recipe": None}]
    # It can still be corrected.
    response = client.patch(f"/api/log/{entry['id']}", json={"servings": 2})
    assert response.json()["nutrition"]["calories"] == 1040


# --- changing -------------------------------------------------------------------------------------


def test_changing_an_entry_changes_only_what_is_said(ana: User, client: TestClient) -> None:
    entry = add(client, "Burek", calories=600, fat=30)

    def change(id: str, **changes) -> dict:
        response = client.patch(f"/api/log/{id}", json=changes)
        assert response.status_code == 200, response.text
        return response.json()

    assert change(entry["id"], name="Cheese burek") == entry | {"name": "Cheese burek"}
    assert change(entry["id"], day="2026-12-21")["day"] == "2026-12-21"
    corrected = change(entry["id"], nutrition={"calories": 550, "protein": 20})
    assert corrected["nutrition"] == UNKNOWN | {"calories": 550, "protein": 20}
    refused = client.patch(f"/api/log/{entry['id']}", json={"servings": 2})
    assert (refused.status_code, "no servings" in refused.json()["detail"]) == (422, True)

    stew = make_recipe(ana, "stew", nutrition=PER_SERVING)
    of_recipe = add(client, recipe_id=str(stew.id), servings=1)
    scaled = change(of_recipe["id"], servings=0.5)
    assert scaled["nutrition"] == {"calories": 260, "protein": 15.8, "carbs": 30, "fat": 6}
    both = change(of_recipe["id"], servings=2, nutrition={"calories": 900})
    assert (both["servings"], both["nutrition"]) == (2, UNKNOWN | {"calories": 900})


def test_deleting_an_entry(client: TestClient) -> None:
    entry = add(client, "Burek", calories=600)
    assert client.delete(f"/api/log/{entry['id']}").status_code == 204
    assert client.delete(f"/api/log/{entry['id']}").status_code == 404
    assert client.delete("/api/log/nonsense").status_code == 404
    assert page(client)["entries"] == []


# --- totals, the week and the average -------------------------------------------------------------


def test_a_total_with_an_unknown_value_is_incomplete(client: TestClient) -> None:
    empty = page(client)
    assert empty["total"] == {"nutrition": dict.fromkeys(PER_SERVING, 0), "incomplete": []}
    assert empty["average"] is None

    add(client, "Soup", calories=200.1, protein=10)
    add(client, "Burek", calories=600.2, fat=30)
    assert page(client)["total"] == {
        "nutrition": {"calories": 800.3, "protein": 10, "carbs": None, "fat": 30},
        "incomplete": ["protein", "carbs", "fat"],
    }


def test_the_average_counts_only_days_with_entries(client: TestClient) -> None:
    full = {"protein": 50, "carbs": 100, "fat": 20}
    add(client, "Too early", day="2026-12-15", calories=9000, **full)
    add(client, "First", day="2026-12-16", calories=1000, **full)
    add(client, "Second", day="2026-12-20", calories=1500, **full)
    add(client, "Third", day="2026-12-20", calories=500, protein=10, carbs=0)
    add(client, "Too late", day="2026-12-23", calories=9000, **full)

    shown = page(client)
    assert shown["entries"] == []
    assert [day["day"] for day in shown["week"]] == [f"2026-12-{n}" for n in range(16, 23)]
    totals = [day["total"] and day["total"]["nutrition"]["calories"] for day in shown["week"]]
    assert totals == [1000, None, None, None, 2000, None, None]
    assert shown["average"] == {
        "nutrition": {"calories": 1500, "protein": 55, "carbs": 100, "fat": 20},
        "incomplete": ["fat"],
    }


def test_a_day_must_be_a_date(client: TestClient) -> None:
    for wrong in ("today", "2026-13-01", "0001-01-01", "9999-12-31"):
        assert client.get("/api/log", params={"day": wrong}).status_code == 422
    assert client.get("/api/log").status_code == 422


def test_recent_entries_are_the_last_of_each_name(client: TestClient) -> None:
    add(client, "Burek", calories=600)
    add(client, "Coffee", calories=30)
    add(client, "BUREK", day="2026-12-01", calories=550)
    recent = client.get("/api/log/recent").json()
    assert [(e["name"], e["nutrition"]["calories"]) for e in recent] == [
        ("BUREK", 550),
        ("Coffee", 30),
    ]


# --- targets --------------------------------------------------------------------------------------


def test_targets_are_all_optional_and_replaced_together(client: TestClient) -> None:
    assert client.get("/api/targets").json() == UNKNOWN
    saved = client.put("/api/targets", json={"calories": 2000, "protein": 150.04})
    assert saved.json() == UNKNOWN | {"calories": 2000, "protein": 150}
    assert page(client)["targets"] == saved.json()
    assert client.put("/api/targets", json={"protein": 160}).json() == UNKNOWN | {"protein": 160}
    for wrong in ({"protein": 0}, {"protein": -5}, {"fat": "low"}, {"calories": 20_001}):
        assert client.put("/api/targets", json=wrong).status_code == 422
    assert client.get("/api/targets").json() == UNKNOWN | {"protein": 160}


# --- privacy --------------------------------------------------------------------------------------


def test_nobody_else_can_read_or_change_them(ana, ben, client, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    stew = make_recipe(ana, "stew", nutrition=PER_SERVING)
    share(client, stew, "ben@example.com")
    add(client, recipe_id=str(stew.id), servings=1)
    entry = add(client, "Secret cake", calories=1234)
    client.put("/api/targets", json={"calories": 1999})
    before = page(client)

    bens = signed_in_client(ben)
    theirs = page(bens)
    assert (theirs["entries"], theirs["average"], theirs["targets"]) == ([], None, UNKNOWN)
    assert bens.get("/api/log/recent").json() == []
    url = f"/api/log/{entry['id']}"
    assert bens.patch(url, json={"name": "Mine"}).status_code == 404
    assert bens.delete(url).status_code == 404
    bens.put("/api/targets", json={"calories": 1000})
    # Nothing about the log is in the shared recipe.
    shown = bens.get(f"/api/recipes/{stew.address}").json()
    assert not {"log", "entries", "servings_eaten"} & set(shown)

    nobody = TestClient(app)
    assert nobody.get("/api/log", params={"day": DAY}).status_code == 401
    assert nobody.get("/api/log/recent").status_code == 401
    assert nobody.post("/api/log", json={}).status_code == 401
    assert nobody.patch(url, json={}).status_code == 401
    assert nobody.delete(url).status_code == 401
    assert nobody.get("/api/targets").status_code == 401
    assert nobody.put("/api/targets", json={}).status_code == 401

    assert page(client) == before
    assert "Secret cake" not in caplog.text


def test_a_household_shares_recipes_but_not_the_log(ana: User, ben: User, client) -> None:
    live_together(ana, ben)
    stew = make_recipe(ana, "stew", nutrition=PER_SERVING)
    secret = add(client, "Secret cake", calories=1234)
    client.put("/api/targets", json={"calories": 1999})

    bens = signed_in_client(ben)
    assert (page(bens)["entries"], page(bens)["targets"]) == ([], UNKNOWN)
    assert bens.get("/api/log/recent").json() == []
    assert bens.patch(f"/api/log/{secret['id']}", json={"name": "Mine"}).status_code == 404
    assert bens.delete(f"/api/log/{secret['id']}").status_code == 404

    entry = add(bens, recipe_id=str(stew.id), servings=2)
    assert entry["nutrition"]["calories"] == 1040
    assert entry["recipe"]["address"] == stew.address
    assert [e["name"] for e in page(client)["entries"]] == ["Secret cake"]

    move_out(ben)
    [kept] = page(bens)["entries"]
    assert (kept["nutrition"]["calories"], kept["recipe"]) == (1040, None)


def test_they_are_deleted_with_the_user(ana: User, client: TestClient) -> None:
    add(client, "Burek", calories=600)
    client.put("/api/targets", json={"calories": 2000})
    with db.new_session() as s:
        s.execute(delete(User).where(User.id == ana.id))
        s.commit()
        for model in (LogEntry, NutritionTargets):
            assert s.scalar(select(func.count()).select_from(model)) == 0
