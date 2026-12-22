"""Households: inviting, accepting, leaving, and who can read and change what because of them."""

import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from helpers import (
    FakeImageModel,
    image_file,
    live_together,
    make_recipe,
    make_user,
    move_out,
    signed_in_client,
)
from sqlalchemy import func, select, update

from cepi_api import auth, db
from cepi_api.google import GoogleIdentity
from cepi_api.main import app
from cepi_api.models import Household, HouseholdInvitation, Recipe, RecipeShare, User

PHOTO = ("image/jpeg", b"a photo")
TOAST = {
    "title": "Toast",
    "servings": 1,
    "prep_minutes": 0,
    "cook_minutes": 5,
    "ingredients": [{"item": "bread"}],
    "instructions": ["Toast it."],
}


@pytest.fixture
def cleo() -> User:
    return make_user("cleo@example.com")


@pytest.fixture
def stew(ana: User) -> Recipe:
    return make_recipe(ana, "stew", photo=PHOTO)


def count(model: type) -> int:
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(model)) or 0


def invite(user: User, email: str) -> dict:
    response = signed_in_client(user).post("/api/household/invitations", json={"email": email})
    assert response.status_code == 200, response.text
    return response.json()


def received(user: User) -> list[dict]:
    return signed_in_client(user).get("/api/invitations").json()


def names(user: User) -> list[str]:
    """Who is in the user's household, the user first."""
    members = signed_in_client(user).get("/api/household").json()["members"]
    assert [member["me"] for member in members] == [True] + [False] * (len(members) - 1)
    return [member["name"] for member in members]


def listed(user: User) -> list[str]:
    return [card["title"] for card in signed_in_client(user).get("/api/recipes").json()]


def can_load(user: User, recipe: Recipe) -> bool:
    """Whether the user gets the recipe, its photo and a copy: always all or nothing."""
    client = signed_in_client(user)
    page = client.get(f"/api/recipes/{recipe.address}").status_code
    photo = client.get(f"/api/recipes/{recipe.id}/image").status_code
    assert (page, photo) in ((200, 200), (404, 404))
    if page == 404:
        assert client.post(f"/api/recipes/{recipe.id}/copy").status_code == 404
    return page == 200


def check_homes() -> None:
    """Everyone is in one household (the column can't be empty), and none is left over."""
    with db.new_session() as s:
        used = set(s.scalars(select(User.household_id)))
        assert set(s.scalars(select(Household.id))) == used


# --- inviting -------------------------------------------------------------------------------------


def test_someone_alone_is_their_own_household(ana: User) -> None:
    assert signed_in_client(ana).get("/api/household").json() == {
        "members": [{"id": str(ana.id), "name": "ana", "me": True}],
        "invitations": [],
    }
    assert received(ana) == []


def test_an_invitation_gives_nothing_until_it_is_accepted(
    ana: User, ben: User, cleo: User, stew: Recipe
) -> None:
    soup = make_recipe(ben, "soup", photo=PHOTO)

    household = invite(ana, "  Ben@Example.com ")

    [sent] = household["invitations"]
    assert (sent["email"], sent["invited_by"]) == ("ben@example.com", "ana")
    [invitation] = received(ben)
    assert invitation == {"id": sent["id"], "invited_by": "ana", "others": []}
    assert received(cleo) == received(ana) == []
    assert not can_load(ben, stew) and not can_load(ana, soup)
    assert listed(ben) == ["Soup"]

    # It is only for Ben.
    for other in (ana, cleo):
        url = f"/api/invitations/{invitation['id']}"
        assert signed_in_client(other).post(f"{url}/accept").status_code == 404
        assert signed_in_client(other).delete(url).status_code == 204
    assert received(ben) == [invitation]

    accepted = signed_in_client(ben).post(f"/api/invitations/{invitation['id']}/accept")

    assert [member["name"] for member in accepted.json()["members"]] == ["ben", "ana"]
    assert accepted.json()["invitations"] == []
    assert names(ana) == ["ana", "ben"]
    assert can_load(ben, stew) and can_load(ana, soup)
    assert not can_load(cleo, stew)
    assert received(ben) == []
    again = signed_in_client(ben).post(f"/api/invitations/{invitation['id']}/accept")
    assert again.status_code == 404
    check_homes()


def test_an_invitation_waits_for_someone_who_signs_in_later(ana: User, stew: Recipe) -> None:
    before = invite(ana, "dora@example.com")
    with db.new_session() as s:
        # What the sign-in does with what Google says.
        identity = GoogleIdentity("sub-dora", "Dora@Example.com", True, "Dora", None)
        dora = auth._upsert_user(s, identity)
        s.commit()
    check_homes()
    assert names(dora) == ["Dora"]
    # Ana can't tell that the address has an account now.
    assert signed_in_client(ana).get("/api/household").json() == before

    [invitation] = received(dora)
    assert not can_load(dora, stew)
    signed_in_client(dora).post(f"/api/invitations/{invitation['id']}/accept")
    assert can_load(dora, stew)


def test_declining_and_withdrawing(ana: User, ben: User, cleo: User, stew: Recipe) -> None:
    invite(ana, "ben@example.com")
    [invitation] = received(ben)
    for _ in range(2):  # the second time it is already gone
        url = f"/api/invitations/{invitation['id']}"
        assert signed_in_client(ben).delete(url).status_code == 204
    assert signed_in_client(ana).get("/api/household").json()["invitations"] == []
    assert not can_load(ben, stew)

    # Any member can withdraw it, and nobody else.
    live_together(ana, ben)
    [sent] = invite(ana, "cleo@example.com")["invitations"]
    url = f"/api/household/invitations/{sent['id']}"
    signed_in_client(cleo).delete(url)
    assert len(received(cleo)) == 1
    assert signed_in_client(ben).delete(url).json()["invitations"] == []
    assert received(cleo) == []
    late = signed_in_client(cleo).post(f"/api/invitations/{sent['id']}/accept")
    assert late.status_code == 404
    assert not can_load(cleo, stew)


@pytest.mark.parametrize(
    ("email", "message"),
    [
        ("ben", "This isn't an email address."),
        ("cleo\x00@example.com", "This isn't an email address."),
        ("Ana@example.com", "This is your own address."),
        ("Ben@example.com", "This person is already in your household."),
    ],
)
def test_an_address_that_cannot_be_invited(ana: User, ben: User, email: str, message: str) -> None:
    live_together(ana, ben)
    client = signed_in_client(ana)
    response = client.post("/api/household/invitations", json={"email": email})
    assert (response.status_code, response.json()) == (422, {"detail": message})
    assert count(HouseholdInvitation) == 0


def test_inviting_twice_is_once(ana: User, ben: User) -> None:
    live_together(ana, ben)
    invite(ana, "cleo@example.com")
    [sent] = invite(ben, "CLEO@example.com")["invitations"]
    assert sent["invited_by"] == "ana"


def test_someone_who_lives_with_others_has_to_leave_first(
    ana: User, ben: User, cleo: User, stew: Recipe
) -> None:
    live_together(ben, cleo)
    invite(ana, "ben@example.com")
    [invitation] = received(ben)
    url = f"/api/invitations/{invitation['id']}/accept"

    refused = signed_in_client(ben).post(url)

    assert refused.status_code == 422
    assert "Leave it first" in refused.json()["detail"]
    assert names(ben) == ["ben", "cleo"]
    assert not can_load(ben, stew)

    move_out(ben)
    assert signed_in_client(ben).post(url).status_code == 200
    assert names(ana) == ["ana", "ben"]
    assert names(cleo) == ["cleo"]
    check_homes()


def test_the_invited_see_names_and_no_address_but_the_inviters(ana: User, ben: User) -> None:
    dora = make_user("dora@example.com")
    live_together(ana, ben, dora)
    with db.new_session() as s:
        s.execute(update(User).where(User.id.in_([ana.id, ben.id])).values(name=None))
        s.commit()
    assert names(dora) == ["dora", "ana@example.com", "ben@example.com"]

    invite(ana, "cleo@example.com")
    [invitation] = received(make_user("cleo@example.com"))
    assert invitation["invited_by"] == "ana@example.com"
    assert sorted(invitation["others"], key=str) == [None, "dora"]


def test_household_routes_need_a_session(ana: User) -> None:
    nobody = TestClient(app)
    some_id = uuid.uuid4()
    for response in (
        nobody.get("/api/household"),
        nobody.post("/api/household/invitations", json={"email": "ben@example.com"}),
        nobody.delete(f"/api/household/invitations/{some_id}"),
        nobody.delete(f"/api/household/members/{ana.id}"),
        nobody.get("/api/invitations"),
        nobody.post(f"/api/invitations/{some_id}/accept"),
        nobody.delete(f"/api/invitations/{some_id}"),
    ):
        assert response.status_code == 401


# --- reading and changing -------------------------------------------------------------------------


def test_members_read_everything_of_each_other_and_nobody_else_does(
    ana: User, ben: User, cleo: User, stew: Recipe
) -> None:
    live_together(ana, ben)
    late = make_recipe(ben, "apple-pie", photo=PHOTO)  # saved after they moved together

    cards = signed_in_client(ben).get("/api/recipes").json()
    assert [(card["title"], card["mine"], card["owner_name"]) for card in cards] == [
        ("Apple Pie", True, "ben"),
        ("Stew", False, "ana"),
    ]
    assert signed_in_client(ben).get(cards[1]["image_url"]).content == PHOTO[1]
    assert listed(ana) == ["Apple Pie", "Stew"]
    shown = signed_in_client(ben).get(f"/api/recipes/{stew.address}").json()
    assert (shown["mine"], shown["in_household"], shown["owner_name"]) == (False, True, "ana")

    for recipe in (stew, late):
        assert can_load(ana, recipe) and can_load(ben, recipe)
        assert not can_load(cleo, recipe)
    assert listed(cleo) == []


def test_a_member_without_a_name_goes_by_their_address(ana: User, ben: User, stew: Recipe) -> None:
    live_together(ana, ben)
    with db.new_session() as s:
        s.execute(update(User).where(User.id == ana.id).values(name=None))
        s.commit()
    client = signed_in_client(ben)
    assert client.get("/api/recipes").json()[0]["owner_name"] == "ana@example.com"
    assert client.get(f"/api/recipes/{stew.address}").json()["owner_name"] == "ana@example.com"


def test_a_member_cannot_change_share_or_generate(
    ana: User, ben: User, image_model: FakeImageModel
) -> None:
    live_together(ana, ben)
    plain = make_recipe(ana, "plain")
    owner, member = signed_in_client(ana), signed_in_client(ben)
    before = owner.get(f"/api/recipes/{plain.address}").json()
    assert before["photo_generation"] is not None
    assert member.get(f"/api/recipes/{plain.address}").json()["photo_generation"] is None

    url = f"/api/recipes/{plain.id}"
    for response in (
        member.put(url, json=TOAST),
        member.delete(url),
        member.put(f"{url}/image", content=image_file()),
        member.delete(f"{url}/image"),
        member.post(f"{url}/image/generate", json={"wish": ""}),
        member.get(f"{url}/sharing"),
        member.post(f"{url}/sharing/people", json={"email": "cleo@example.com"}),
        member.post(f"{url}/sharing/link"),
        member.delete(f"{url}/sharing/link"),
    ):
        assert response.status_code == 404, response.request.url

    assert owner.get(f"/api/recipes/{plain.address}").json() == before
    assert (image_model.jobs, count(RecipeShare)) == ([], 0)


def test_a_copy_is_the_members_own_and_stays_after_leaving(
    ana: User, ben: User, stew: Recipe
) -> None:
    live_together(ana, ben)
    client = signed_in_client(ben)
    copy = client.post(f"/api/recipes/{stew.id}/copy").json()
    assert (copy["mine"], copy["owner_name"]) == (True, "ben")
    assert client.put(f"/api/recipes/{copy['id']}", json=TOAST).status_code == 200
    assert listed(ana) == ["Stew", "Toast"]

    move_out(ben)

    assert listed(ben) == ["Toast"]
    assert client.get(copy["image_url"]).content == PHOTO[1]
    assert listed(ana) == ["Stew"]


# --- leaving and removing -------------------------------------------------------------------------


@pytest.mark.parametrize("way", ["leaves", "is removed"])
def test_access_ends_at_once_in_both_directions(
    ana: User, ben: User, cleo: User, stew: Recipe, way: str
) -> None:
    live_together(ana, ben, cleo)
    soup = make_recipe(ben, "soup", photo=PHOTO)
    client = signed_in_client(ben)
    etag = client.get(f"/api/recipes/{stew.id}/image").headers["etag"]

    for _ in range(2):  # the second time there is nothing left to do
        move_out(ben, removed_by=None if way == "leaves" else cleo)

    assert names(ben) == ["ben"]
    assert names(ana) == ["ana", "cleo"]
    assert not can_load(ben, stew)
    assert not can_load(ana, soup) and not can_load(cleo, soup)
    cached = client.get(f"/api/recipes/{stew.id}/image", headers={"If-None-Match": etag})
    assert cached.status_code == 404
    assert (listed(ben), listed(ana)) == (["Soup"], ["Stew"])
    assert can_load(ben, soup) and can_load(ana, stew) and can_load(cleo, stew)
    check_homes()


def test_only_members_can_remove_and_only_members(ana: User, ben: User, cleo: User) -> None:
    live_together(ana, ben)
    move_out(ben, removed_by=cleo)
    assert names(ana) == ["ana", "ben"]
    move_out(cleo, removed_by=ana)
    move_out(cleo)  # alone already
    assert names(cleo) == ["cleo"]
    check_homes()


def test_whoever_is_out_cannot_bring_others_in(ana: User, ben: User, cleo: User) -> None:
    live_together(ana, ben)
    invite(ben, "cleo@example.com")
    invite(ana, "dora@example.com")
    move_out(ben, removed_by=ana)
    assert received(cleo) == []
    household = signed_in_client(ana).get("/api/household").json()
    assert [each["email"] for each in household["invitations"]] == ["dora@example.com"]


def test_a_person_can_come_back(ana: User, ben: User, stew: Recipe) -> None:
    live_together(ana, ben)
    move_out(ben, removed_by=ana)
    live_together(ana, ben)
    assert can_load(ben, stew)


# --- next to sharing ------------------------------------------------------------------------------


def test_sharing_stays_as_it_is_whoever_joins_or_leaves(
    ana: User, ben: User, cleo: User, stew: Recipe
) -> None:
    owner = signed_in_client(ana)
    for person in (ben, cleo):
        owner.post(f"/api/recipes/{stew.id}/sharing/people", json={"email": person.email})
    link = owner.post(f"/api/recipes/{stew.id}/sharing/link").json()["link"]
    sharing = owner.get(f"/api/recipes/{stew.id}/sharing").json()

    def shared_with(user: User) -> list[str]:
        cards = signed_in_client(user).get("/api/shared-with-me").json()
        return [card["title"] for card in cards]

    def check() -> None:
        assert can_load(ben, stew) and can_load(cleo, stew)
        assert shared_with(cleo) == ["Stew"]
        assert owner.get(f"/api/recipes/{stew.id}/sharing").json() == sharing
        public = TestClient(app).get(link.replace("http://localhost/", "/api/"))
        assert public.status_code == 200

    check()
    assert shared_with(ben) == ["Stew"]

    live_together(ana, ben)
    check()
    # Now it is in the household's list, once.
    assert (shared_with(ben), listed(ben)) == ([], ["Stew"])
    # What someone outside shares is only for the person it is shared with.
    tart = make_recipe(cleo, "tart", photo=PHOTO)
    url = f"/api/recipes/{tart.id}/sharing/people"
    signed_in_client(cleo).post(url, json={"email": "ben@example.com"})
    assert (shared_with(ben), listed(ben)) == (["Tart"], ["Stew"])
    assert can_load(ben, tart) and not can_load(ana, tart)

    move_out(ben)
    check()
    assert shared_with(ben) == ["Stew", "Tart"]
    shown = signed_in_client(ben).get(f"/api/recipes/{stew.address}").json()
    assert (shown["in_household"], shown["owner_name"]) == (False, "ana")


# --- two requests at once -------------------------------------------------------------------------


def at_once(*requests: Callable[[], object]) -> list:
    barrier = threading.Barrier(len(requests))

    def run(request: Callable[[], object]) -> object:
        barrier.wait()
        return request()

    with ThreadPoolExecutor(len(requests)) as pool:
        return list(pool.map(run, requests))


def accepting(user: User, invitation_id: str) -> Callable[[], int]:
    client = signed_in_client(user)
    return lambda: client.post(f"/api/invitations/{invitation_id}/accept").status_code


def leaving(user: User, person: User | None = None) -> Callable[[], int]:
    client = signed_in_client(user)
    return lambda: client.delete(f"/api/household/members/{(person or user).id}").status_code


def inviting(user: User, email: str) -> Callable[[], int]:
    client = signed_in_client(user)
    return lambda: client.post("/api/household/invitations", json={"email": email}).status_code


ROUNDS = 8


def three(n: int) -> tuple[User, User, User]:
    a, b, c = (make_user(f"{name}{n}@example.com") for name in ("ana", "ben", "cleo"))
    return a, b, c


def test_accepting_two_invitations_at_once_joins_one() -> None:
    for n in range(ROUNDS):
        a, b, c = three(n)
        invite(a, b.email)
        invite(c, b.email)
        answers = at_once(*(accepting(b, invitation["id"]) for invitation in received(b)))
        assert sorted(answers) == [200, 422]
        assert len(names(b)) == 2
        assert sorted([len(names(a)), len(names(c))]) == [1, 2]
        check_homes()


def test_accepting_each_others_invitation_at_once_ends_in_one_household() -> None:
    for n in range(ROUNDS):
        a, b, _ = three(n)
        invite(a, b.email)
        invite(b, a.email)
        answers = at_once(accepting(a, received(a)[0]["id"]), accepting(b, received(b)[0]["id"]))
        # The second one finds its invitation gone, with the household it came from.
        assert sorted(answers) == [200, 404]
        assert len(names(a)) == len(names(b)) == 2
        assert count(HouseholdInvitation) == 0
        check_homes()


def test_joining_someone_who_moves_away_at_the_same_time() -> None:
    for n in range(ROUNDS):
        a, b, c = three(n)
        invite(a, b.email)
        invite(c, a.email)
        joined, moved = at_once(
            accepting(b, received(b)[0]["id"]), accepting(a, received(a)[0]["id"])
        )
        # Either Ben came first and Ana isn't alone any more, or her old household is gone.
        assert (joined, moved) in ((200, 422), (404, 200))
        assert len(names(a)) == 2
        check_homes()


def test_leaving_removing_and_inviting_at_once() -> None:
    for n in range(ROUNDS):
        a, b, c = three(n)
        live_together(a, b)
        answers = at_once(
            leaving(a, b),
            leaving(b, a),
            leaving(b),
            inviting(b, c.email),
        )
        assert answers == [200] * 4
        assert names(a) == [f"ana{n}"]
        assert names(b) == [f"ben{n}"]
        check_homes()
