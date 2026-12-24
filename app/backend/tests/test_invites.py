"""Invite links: who gets in by one, once, and what a link into a household does."""

import logging
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from helpers import (
    ANA,
    FakeGoogle,
    at_once,
    call_mcp,
    connect,
    household_link,
    live_together,
    make_user,
    move_out,
    query_of,
    signed_in_client,
    token_of,
    works,
)
from sqlalchemy import func, select, update

from cepi_api import db, guests
from cepi_api.auth import SESSION_COOKIE, STATE_COOKIE
from cepi_api.config import get_settings
from cepi_api.google import GoogleError, GoogleIdentity
from cepi_api.main import app
from cepi_api.models import HouseholdInvitation, InviteLink, User

EVE = GoogleIdentity("sub-eve", "Eve@Example.com", True, "Eve", None)
FAY = GoogleIdentity("sub-fay", "fay@example.com", True, "Fay", None)


@pytest.fixture
def cleo() -> User:
    return make_user("cleo@example.com")


def browser() -> TestClient:
    return TestClient(app, follow_redirects=False)


def app_link(user: User) -> str:
    """Makes a link into CEPI; returns its token."""
    made = signed_in_client(user).post("/api/invite-links")
    assert made.status_code == 200, made.text
    return token_of(made.json()["link"])


def to_google(client: TestClient, token: str) -> str:
    """Presses the button on the link's page; returns the `state` that Google brings back."""
    response = client.post("/api/auth/google/login", data={"invite": token})
    assert response.status_code == 303
    assert token not in response.headers["location"]
    return query_of(response.headers["location"])["state"]


def back(client: TestClient, state: str, **params: str) -> str:
    """Google sends the browser back; returns the page it goes on to."""
    params = params or {"code": "auth-code"}
    response = client.get("/api/auth/google/callback", params={"state": state, **params})
    assert response.status_code == 303
    return response.headers["location"]


def come_in(google: FakeGoogle, token: str, who: GoogleIdentity) -> tuple[TestClient, str]:
    google.identity = who
    client = browser()
    return client, back(client, to_google(client, token))


def sign_in(google: FakeGoogle, who: GoogleIdentity) -> tuple[TestClient, str]:
    """As on any later day, without a link."""
    google.identity = who
    client = browser()
    location = client.get("/api/auth/google/login").headers["location"]
    return client, back(client, query_of(location)["state"])


def look(token: str, user: User | None = None):
    client = signed_in_client(user) if user else browser()
    return client.post("/api/invite-links/look", json={"token": token})


def is_gone(token: str) -> bool:
    response = look(token)
    assert response.status_code in (200, 404)
    if response.status_code == 404:
        assert response.json() == {"detail": "This link doesn't work"}
    return response.status_code == 404


def is_in(client: TestClient) -> bool:
    return client.get("/api/me").status_code == 200


def count(model: type) -> int:
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(model)) or 0


def refused(token: str) -> str:
    return f"/invite?auth_error=not_invited#{token}"


# --- a link into CEPI -----------------------------------------------------------------------------


def test_a_link_lets_one_person_in_for_good(google, ana: User) -> None:
    token = app_link(ana)
    eve, page = come_in(google, token, EVE)
    assert (page, is_in(eve)) == ("/", True)
    # Only into CEPI.
    assert eve.get("/api/invitations").json() == []
    assert len(eve.get("/api/household").json()["members"]) == 1

    assert is_gone(token)
    fay, page = come_in(google, token, FAY)
    assert (page, is_in(fay)) == (refused(token), False)
    assert count(User) == 2

    later, page = sign_in(google, EVE)
    assert (page, is_in(later)) == ("/", True)


def test_whoever_came_in_by_a_link_can_connect_claude(google, web: TestClient, ana: User) -> None:
    come_in(google, app_link(ana), EVE)
    with db.new_session() as s:
        eve = s.scalars(select(User).where(User.google_sub == EVE.sub)).one()
    tokens = connect(web, eve)
    assert works(web, tokens["access_token"])
    assert call_mcp(web, tokens["access_token"], "tools/list").status_code == 200


def test_whoever_came_in_by_a_link_can_invite_others(google, ana: User) -> None:
    eve, _ = come_in(google, app_link(ana), EVE)
    token = token_of(eve.post("/api/invite-links").json()["link"])
    fay, page = come_in(google, token, FAY)
    assert (page, is_in(fay)) == ("/", True)


def test_looking_and_starting_to_sign_in_do_not_use_a_link(google, ana: User) -> None:
    token = app_link(ana)
    for _ in range(3):
        assert look(token).json() == {"household": False, "invited_by": "ana", "state": "open"}
    client = browser()
    # Changed their mind at Google, or it failed: the link's page is there to try again.
    state = to_google(client, token)
    assert back(client, state, error="access_denied") == f"/invite?auth_error=cancelled#{token}"
    google.error = GoogleError("down")
    assert back(client, to_google(client, token)) == f"/invite?auth_error=google#{token}"
    google.error = None
    unverified = GoogleIdentity("sub-eve", "eve@example.com", False)
    assert come_in(google, token, unverified)[1] == f"/invite?auth_error=unverified#{token}"
    assert count(User) == 1
    assert is_in(come_in(google, token, EVE)[0])


def test_the_link_belongs_to_the_browser_that_opened_it(google, ana: User) -> None:
    google.identity = EVE
    opened, other = browser(), browser()
    state = to_google(opened, app_link(ana))
    assert back(other, state) == "/?auth_error=state"
    # A sign-in of their own doesn't take someone else's link along either.
    location = other.get("/api/auth/google/login").headers["location"]
    assert back(other, state) == "/?auth_error=state"
    assert query_of(location)["state"] != state
    assert not is_in(other)
    cookie = next(c for c in opened.cookies.jar if c.name == STATE_COOKIE)
    assert "HttpOnly" in cookie._rest


def test_who_let_whom_in_can_be_traced_back(google, ana: User, ben: User) -> None:
    eve, _ = come_in(google, app_link(ana), EVE)
    # Ben has access already, so nobody let him in.
    ben_used = GoogleIdentity(ben.google_sub, ben.email, True, "Ben", None)
    come_in(google, household_link(ana), ben_used)
    made = eve.post("/api/invite-links").json()["link"]
    fay, _ = come_in(google, token_of(made), FAY)
    # A later sign-in changes nothing.
    sign_in(google, FAY)
    assert "invited" not in fay.get("/api/me").text

    def lines() -> list[str]:
        with db.new_session() as s:
            return [line.split(",")[0] for line in guests.tree(s, get_settings())]

    assert [line for line in lines() if "Ben" not in line and ben.email not in line] == [
        f"{ana.name} <{ana.email}>" if ana.name else ana.email,
        "    Eve <Eve@Example.com>",
        "        Fay <fay@example.com>",
    ]
    assert sum(ben.email in line and not line.startswith(" ") for line in lines()) == 1

    # Whoever deletes their account is forgotten here too; those they let in stay in.
    assert eve.delete("/api/me").status_code == 204
    assert "Fay <fay@example.com>" in lines()
    assert fay.get("/api/me").status_code == 200


def test_two_who_let_each_other_in_are_both_listed_once(ana: User, ben: User) -> None:
    with db.new_session() as s:
        for one, other in ((ana, ben), (ben, ana)):
            s.execute(update(User).where(User.id == one.id).values(invited_by_id=other.id))
        s.commit()
        assert len(guests.tree(s, get_settings())) == 2


def test_two_people_at_once_get_in_only_once(google, ana: User) -> None:
    for n in range(8):
        token = app_link(ana)
        clients = [browser(), browser()]
        states = [to_google(client, token) for client in clients]

        def fetch_identity(*, code: str, **_: str) -> GoogleIdentity:
            return GoogleIdentity(f"sub-{code}", f"{code}@example.com", True)

        google.fetch_identity = fetch_identity
        pages = at_once(
            lambda c=clients[0], s=states[0], n=n: back(c, s, code=f"eve{n}"),
            lambda c=clients[1], s=states[1], n=n: back(c, s, code=f"fay{n}"),
        )
        assert sorted(pages) == ["/", refused(token)]
        assert sorted(is_in(client) for client in clients) == [False, True]
    assert count(User) == 1 + 8


def test_a_refused_account_leaves_the_link_unused(google, ana: User) -> None:
    """The address belongs to another account: nobody comes in, and nothing is used up."""
    token = app_link(ana)
    same_address = GoogleIdentity("sub-other", "cleo@example.com", True)
    make_user("cleo@example.com")
    client, page = come_in(google, token, same_address)
    assert (page, is_in(client)) == (f"/invite?auth_error=conflict#{token}", False)
    assert not is_gone(token)


def test_a_link_works_for_seven_days(google, ana: User) -> None:
    token = app_link(ana)
    with db.new_session() as s:
        link = s.scalars(select(InviteLink)).one()
        assert link.expires_at - link.created_at > timedelta(days=6, hours=23)
        assert token not in (link.token_hash, str(link.id))
        s.execute(update(InviteLink).values(expires_at=datetime.now(UTC)))
        s.commit()
    assert is_gone(token)
    assert come_in(google, token, EVE)[1] == refused(token)
    assert signed_in_client(ana).get("/api/invite-links").json() == []


def test_links_can_be_cancelled_by_who_made_them(google, ana: User, ben: User) -> None:
    kept, cancelled = app_link(ana), app_link(ana)
    client = signed_in_client(ana)
    newest, oldest = client.get("/api/invite-links").json()
    assert newest["created_at"] > oldest["created_at"]
    assert signed_in_client(ben).get("/api/invite-links").json() == []
    signed_in_client(ben).delete(f"/api/invite-links/{newest['id']}")
    assert not is_gone(cancelled)
    for _ in range(2):  # the second time it is already gone
        assert client.delete(f"/api/invite-links/{newest['id']}").json() == [oldest]
    assert is_gone(cancelled) and not is_gone(kept)
    assert come_in(google, cancelled, EVE)[1] == refused(cancelled)


def test_an_unknown_link_is_like_any_that_does_not_work(google) -> None:
    for token in ("made-up", "", "a\x00b", "é"):
        assert is_gone(token)
    assert come_in(google, "made-up", EVE)[1] == refused("made-up")
    # What isn't like a token doesn't get into an address.
    assert come_in(google, "x\r\nSet-Cookie: a=b", EVE)[1] == "/invite?auth_error=not_invited"
    assert look("x" * 101).status_code == 422
    assert count(User) == 0


def test_someone_with_access_does_not_use_up_a_link(google, ana: User, ben: User) -> None:
    token = app_link(ana)
    assert look(token, ana).json()["state"] == "own"
    assert look(token, ben).json()["state"] == "has_access"
    used = signed_in_client(ben).post("/api/invite-links/use", json={"token": token})
    assert used.status_code == 404
    # Also when they only sign in now: the page tells them.
    known = GoogleIdentity("sub-ben@example.com", "ben@example.com", True, "Ben")
    client, page = come_in(google, token, known)
    assert (page, is_in(client)) == (f"/invite#{token}", True)
    assert not is_gone(token)
    with db.new_session() as s:
        assert s.get_one(User, ben.id).let_in_at is None


def test_link_routes_need_a_session(ana: User) -> None:
    nobody = browser()
    token = household_link(ana)
    for response in (
        nobody.get("/api/invite-links"),
        nobody.post("/api/invite-links"),
        nobody.delete(f"/api/invite-links/{ana.id}"),
        nobody.post("/api/invite-links/use", json={"token": token}),
    ):
        assert response.status_code == 401
    assert not is_gone(token)


def test_the_page_never_shows_an_address(ana: User) -> None:
    with db.new_session() as s:
        s.execute(update(User).values(name=None))
        s.commit()
    assert look(app_link(ana)).json()["invited_by"] is None


# --- ALLOWED_EMAILS -------------------------------------------------------------------------------


def test_whoever_is_taken_off_the_allowlist_is_out(google, allowlist) -> None:
    client, page = sign_in(google, ANA)
    assert (page, is_in(client)) == ("/", True)
    links = [
        client.post(url).json()["link"] for url in ("/api/invite-links", "/api/household/links")
    ]

    get_settings().allowed_emails = "ben@example.com"
    # At once, also where they are signed in, and an account isn't enough to come back.
    assert not is_in(client)
    again, page = sign_in(google, ANA)
    assert (page, is_in(again)) == ("/?auth_error=not_invited", False)
    # Nor do they let others in.
    for link in links:
        assert is_gone(token_of(link))
        assert come_in(google, token_of(link), EVE)[1] == refused(token_of(link))

    get_settings().allowed_emails = "ana@example.com"
    assert is_in(client)


def test_whoever_is_off_the_allowlist_can_be_invited_by_a_link(google, ben, allowlist) -> None:
    sign_in(google, ANA)
    get_settings().allowed_emails = "ben@example.com"
    client, page = come_in(google, app_link(ben), ANA)
    assert (page, is_in(client)) == ("/", True)
    assert is_in(sign_in(google, ANA)[0])


def test_a_used_link_does_not_depend_on_who_made_it(google, ana: User, allowlist) -> None:
    eve, _ = come_in(google, app_link(ana), EVE)
    get_settings().allowed_emails = ""
    assert is_in(eve)


# --- a link into a household ----------------------------------------------------------------------


def test_a_household_link_lets_in_and_leaves_the_invitation(google, ana: User) -> None:
    token = household_link(ana)
    assert look(token).json() == {"household": True, "invited_by": "ana", "state": "open"}
    eve, page = come_in(google, token, EVE)
    [invitation] = eve.get("/api/invitations").json()
    assert page == f"/groceries?invitation={invitation['id']}"
    assert (invitation["invited_by"], invitation["others"]) == ("ana", [])
    # Nobody joins before they say so.
    assert len(eve.get("/api/household").json()["members"]) == 1
    home = signed_in_client(ana).get("/api/household").json()
    assert (len(home["members"]), home["links"]) == (1, [])
    assert [each["email"] for each in home["invitations"]] == ["eve@example.com"]

    joined = eve.post(f"/api/invitations/{invitation['id']}/accept").json()
    assert [member["name"] for member in joined["members"]] == ["Eve", "ana"]
    assert is_gone(token)


def test_declining_the_household_keeps_the_access(google, ana: User) -> None:
    eve, page = come_in(google, household_link(ana), EVE)
    eve.delete(f"/api/invitations/{query_of(page)['invitation']}")
    assert count(HouseholdInvitation) == 0
    assert is_in(eve) and is_in(sign_in(google, EVE)[0])


def test_someone_with_access_uses_a_household_link_for_the_invitation(
    google, ana: User, ben: User, cleo: User
) -> None:
    token = household_link(ana)
    assert look(token, ben).json()["state"] == "open"
    # Signing in first only leads back to the page, which asks.
    known = GoogleIdentity("sub-ben@example.com", "ben@example.com", True, "Ben")
    client, page = come_in(google, token, known)
    assert page == f"/invite#{token}"
    assert client.get("/api/invitations").json() == []

    page = client.post("/api/invite-links/use", json={"token": token}).json()["page"]
    [invitation] = client.get("/api/invitations").json()
    assert page == f"/groceries?invitation={invitation['id']}"
    late = signed_in_client(cleo).post("/api/invite-links/use", json={"token": token})
    assert late.status_code == 404
    assert is_gone(token)


def test_two_members_to_be_use_a_household_link_once(ana: User, ben: User, cleo: User) -> None:
    clients = [signed_in_client(ben), signed_in_client(cleo)]
    for _ in range(8):
        body = {"token": household_link(ana)}
        requests = [
            lambda c=c, b=body: c.post("/api/invite-links/use", json=b).status_code for c in clients
        ]
        assert sorted(at_once(*requests)) == [200, 404]


def test_a_household_link_is_not_for_its_members(ana: User, ben: User) -> None:
    live_together(ana, ben)
    token = household_link(ana)
    assert look(token, ana).json()["state"] == "own"
    assert look(token, ben).json()["state"] == "member"
    for user in (ana, ben):
        used = signed_in_client(user).post("/api/invite-links/use", json={"token": token})
        assert used.status_code == 404
    assert not is_gone(token)


def test_any_member_sees_and_cancels_a_household_link(ana: User, ben: User, cleo: User) -> None:
    live_together(ana, ben)
    token = household_link(ana)
    [link] = signed_in_client(ben).get("/api/household").json()["links"]
    assert link["made_by"] == "ana"
    # It isn't among the links into CEPI, and can't be cancelled as one or from outside.
    assert signed_in_client(ana).get("/api/invite-links").json() == []
    signed_in_client(ana).delete(f"/api/invite-links/{link['id']}")
    signed_in_client(cleo).delete(f"/api/household/links/{link['id']}")
    assert not is_gone(token)
    cancelled = signed_in_client(ben).delete(f"/api/household/links/{link['id']}")
    assert cancelled.json()["links"] == []
    assert is_gone(token)


@pytest.mark.parametrize("removed", [True, False])
def test_a_household_link_stops_when_its_maker_goes(google, ana, ben, removed: bool) -> None:
    live_together(ana, ben)
    into_household, into_cepi, anas = household_link(ben), app_link(ben), household_link(ana)
    move_out(ben, removed_by=ana if removed else None)
    assert is_gone(into_household)
    assert come_in(google, into_household, EVE)[1] == refused(into_household)
    assert not is_gone(into_cepi) and not is_gone(anas)


def test_links_into_a_household_go_with_it(ana: User, ben: User) -> None:
    token = household_link(ben)
    live_together(ana, ben)
    assert is_gone(token)
    assert count(InviteLink) == 0


def test_leaving_while_the_link_is_used_leaves_no_invitation_behind(ana: User, ben: User) -> None:
    for n in range(8):
        live_together(ana, ben)
        guest = signed_in_client(make_user(f"guest{n}@example.com"))
        body = {"token": household_link(ben)}
        leaver = signed_in_client(ben)
        at_once(
            lambda c=guest, b=body: c.post("/api/invite-links/use", json=b).status_code,
            lambda c=leaver: c.delete(f"/api/household/members/{ben.id}").status_code,
        )
        assert count(HouseholdInvitation) == 0


# --- tokens ---------------------------------------------------------------------------------------


def test_tokens_are_in_no_log_and_no_address_that_is_sent(google, ana, caplog) -> None:
    caplog.set_level(logging.DEBUG)
    token = household_link(ana)
    look(token)
    client = browser()
    back(client, to_google(client, token), error="access_denied")
    google.error = GoogleError("down")
    back(client, to_google(client, token))
    google.error = None
    come_in(google, token, EVE)
    come_in(google, token, FAY)
    assert caplog.records
    assert token not in caplog.text
    assert "eve@example.com" not in caplog.text.lower()
    assert SESSION_COOKIE not in caplog.text


@pytest.mark.parametrize(("sent", "language"), [("hr", "hr"), ("en", "en"), ("de", "en")])
def test_a_new_account_gets_the_language_of_the_links_page(
    google, ana: User, sent: str, language: str
) -> None:
    google.identity = EVE
    client = browser()
    form = {"invite": app_link(ana), "language": sent}
    asked = client.post("/api/auth/google/login", data=form)
    back(client, query_of(asked.headers["location"])["state"])
    assert client.get("/api/me").json()["language"] == language
