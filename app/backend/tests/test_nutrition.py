"""The nutrition of a recipe: saving it, when it is outdated, and who sees it."""

import pytest
from fastapi.testclient import TestClient
from helpers import live_together, make_recipe, signed_in_client

from cepi_api.main import app
from cepi_api.models import User

PER_SERVING = {"calories": 520, "protein": 31.5, "carbs": 60, "fat": 12}
OTHER = {"calories": 480, "protein": 30, "carbs": 55, "fat": 11}
STEW = {
    "language": "en",
    "title": "Bean Stew",
    "servings": 4,
    "prep_minutes": 15,
    "cook_minutes": 75,
    "ingredients": [
        {"item": "bean", "amount": 400, "unit": "g", "note": "soaked"},
        {"group": "For the base", "items": [{"item": "onion", "amount": 0.333, "unit": "piece"}]},
    ],
    "instructions": ["Fry the base.", "Simmer."],
}
MORE_BEANS = [{**STEW["ingredients"][0], "amount": 500}, STEW["ingredients"][1]]


class Stew:
    """A saved recipe with nutrition, and saves of it that change something."""

    def __init__(self, owner: User) -> None:
        self.client = signed_in_client(owner)
        response = self.client.post("/api/recipes", json=STEW | {"nutrition": PER_SERVING})
        assert response.status_code == 201, response.text
        self.id = response.json()["id"]
        assert response.json()["nutrition"] == PER_SERVING | {"outdated": False}

    def save(self, **changes) -> dict | None:
        """Returns the nutrition afterwards."""
        response = self.client.put(f"/api/recipes/{self.id}", json=STEW | changes)
        assert response.status_code == 200, response.text
        return response.json()["nutrition"]


@pytest.fixture
def stew(ana: User) -> Stew:
    return Stew(ana)


UP_TO_DATE = PER_SERVING | {"outdated": False}
OUTDATED = PER_SERVING | {"outdated": True}


@pytest.mark.parametrize("mentioned", [{}, {"nutrition": None}, {"nutrition": PER_SERVING}])
@pytest.mark.parametrize(
    "change",
    [
        {"servings": 2},
        {"ingredients": MORE_BEANS},
        {"ingredients": STEW["ingredients"][:1]},
        {"ingredients": [*STEW["ingredients"], {"item": "oil"}]},
        {"ingredients": [{**STEW["ingredients"][0], "note": "canned"}, STEW["ingredients"][1]]},
        {"ingredients": [{**STEW["ingredients"][0], "optional": True}, STEW["ingredients"][1]]},
    ],
)
def test_a_change_to_the_basis_marks_untouched_values(stew: Stew, change, mentioned) -> None:
    assert stew.save(**change, **mentioned) == OUTDATED
    # It stays, whatever is saved next, until someone looks at the values.
    assert stew.save(**change, title="Chili") == OUTDATED


@pytest.mark.parametrize(
    "change",
    [
        {},
        {"meals": ["dinner"]},
        {"title": "Chili", "cook_minutes": 5, "instructions": ["Wait."], "notes": ["Nice."]},
        {"ingredients": STEW["ingredients"][::-1]},
        {"ingredients": [*STEW["ingredients"][:1], *STEW["ingredients"][1]["items"]]},
    ],
)
def test_other_changes_leave_the_values_as_they_are(stew: Stew, change: dict) -> None:
    assert stew.save(**change) == UP_TO_DATE


def test_changing_or_confirming_the_values_takes_the_mark_away(stew: Stew) -> None:
    assert stew.save(servings=2, nutrition=OTHER) == OTHER | {"outdated": False}
    assert stew.save(servings=3) == OTHER | {"outdated": True}
    assert stew.save(servings=3, nutrition=PER_SERVING) == UP_TO_DATE
    confirmed = {"nutrition": PER_SERVING, "nutrition_confirmed": True}
    assert stew.save(servings=5, **confirmed) == UP_TO_DATE
    assert stew.save(servings=6) == OUTDATED
    assert stew.save(servings=6, nutrition_confirmed=True) == UP_TO_DATE


def test_only_an_explicit_removal_removes_them(stew: Stew) -> None:
    assert stew.save(nutrition=None) == UP_TO_DATE
    stew.save(servings=2)
    assert stew.save(servings=2, remove_nutrition=True) is None
    # Without values there is nothing to be outdated or confirmed.
    assert stew.save(servings=3, nutrition_confirmed=True) is None
    assert stew.save(servings=3, nutrition=OTHER) == OTHER | {"outdated": False}


def test_all_four_values_or_none_within_limits(ana: User) -> None:
    client = signed_in_client(ana)

    def problems(nutrition: dict, **more) -> set:
        body = STEW | {"nutrition": nutrition} | more
        recipe = make_recipe(ana, "x")
        response = client.put(f"/api/recipes/{recipe.id}", json=body)
        assert response.status_code == 422
        return {(*e["loc"][1:], e["type"]) for e in response.json()["detail"]}

    assert problems({"calories": 1, "protein": "a lot", "carbs": -1, "salt": 2}) == {
        ("nutrition", "protein", "float_type"),
        ("nutrition", "carbs", "greater_than_equal"),
        ("nutrition", "fat", "missing"),
        ("nutrition", "salt", "extra_forbidden"),
    }
    assert problems(PER_SERVING | {"fat": 5001}) == {("nutrition", "fat", "less_than_equal")}
    assert problems(PER_SERVING, remove_nutrition=True) == {("nutrition_and_removal",)}


def test_values_are_kept_to_one_decimal_and_compared_like_that(stew: Stew) -> None:
    precise = PER_SERVING | {"protein": 31.4567}
    assert stew.save(nutrition=precise)["protein"] == 31.5
    assert stew.save(servings=2, nutrition=precise)["outdated"] is True


def test_readers_the_link_and_copies_have_it_with_the_mark(ana: User, ben: User, stew) -> None:
    stew.save(servings=2)
    url = f"/api/recipes/{stew.id}"
    live_together(ana, ben)
    link = stew.client.post(f"{url}/sharing/link").json()["link"]
    public = "/api/shared/" + link.rsplit("/", 1)[1]
    bens = signed_in_client(ben)

    [card] = bens.get("/api/recipes").json()
    assert card["nutrition"] == OUTDATED
    assert bens.get(f"/api/recipes/{card['address']}").json()["nutrition"] == OUTDATED
    assert TestClient(app).get(public).json()["nutrition"] == OUTDATED
    for copy_url in (f"{url}/copy", f"{public}/copy"):
        copy = bens.post(copy_url).json()
        assert copy["nutrition"] == OUTDATED

    # The two have nothing to do with each other afterwards.
    stew.save(servings=2, nutrition=OTHER)
    assert bens.get(f"/api/recipes/{copy['address']}").json()["nutrition"] == OUTDATED
