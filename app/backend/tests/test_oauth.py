"""Connecting an app such as Claude Code: registration, the question, tokens, and ending access."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from helpers import (
    CALLBACK,
    answer,
    authorize,
    call_mcp,
    connect,
    exchange,
    query_of,
    refresh,
    register,
    signed_in_client,
    works,
)
from sqlalchemy import func, select, update

from cepi_api import db, oauth
from cepi_api.auth import SESSION_COOKIE, hash_token
from cepi_api.config import get_settings
from cepi_api.models import AppConnection, OAuthClient, OAuthCode, OAuthToken, User


def count(model: type) -> int:
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(model)) or 0


def change(model: type, **values) -> None:
    with db.new_session() as s:
        s.execute(update(model).values(**values))
        s.commit()


def ago(**time: float) -> datetime:
    return datetime.now(UTC) - timedelta(**time)


@pytest.fixture
def allowlist() -> Iterator[None]:
    """Lets a test change who is invited."""
    settings = get_settings()
    before = settings.allowed_emails
    yield
    settings.allowed_emails = before


# --- finding the sign-in --------------------------------------------------------------------------


def test_without_a_token_the_mcp_points_to_the_sign_in(web: TestClient) -> None:
    response = call_mcp(web, None, "tools/list")
    assert response.status_code == 401
    challenge = response.headers["www-authenticate"]
    metadata_url = "http://localhost/.well-known/oauth-protected-resource/mcp"
    assert f'resource_metadata="{metadata_url}"' in challenge

    resource = web.get(metadata_url).json()
    assert resource["resource"] == "http://localhost/mcp"
    assert resource["authorization_servers"] == ["http://localhost"]
    assert resource["scopes_supported"] == ["cepi"]

    server = web.get("/.well-known/oauth-authorization-server").json()
    assert server["issuer"] == "http://localhost"
    assert server["authorization_endpoint"] == "http://localhost/authorize"
    assert server["token_endpoint"] == "http://localhost/token"
    assert server["registration_endpoint"] == "http://localhost/register"
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["token_endpoint_auth_methods_supported"] == ["none"]
    assert server["grant_types_supported"] == ["authorization_code", "refresh_token"]


def test_other_sites_and_host_names_are_refused(web: TestClient, ana: User) -> None:
    token = connect(web, ana)["access_token"]
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json, text/event-stream"}
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    evil = web.post("/mcp", json=body, headers=headers | {"Origin": "https://evil.example"})
    assert evil.status_code == 403
    rebound = web.post("/mcp", json=body, headers=headers | {"Host": "evil.example"})
    assert rebound.status_code == 421


# --- registration ---------------------------------------------------------------------------------


def test_every_app_is_registered_without_a_secret(web: TestClient) -> None:
    body = {
        "client_name": "  Claude\u202e Code\n ",
        "redirect_uris": [CALLBACK],
        "token_endpoint_auth_method": "client_secret_post",
        "scope": "everything",
    }
    registered = web.post("/register", json=body).json()
    assert registered["client_name"] == "Claude Code"  # nothing that turns text around
    assert registered["token_endpoint_auth_method"] == "none"
    assert registered.get("client_secret") is None
    assert registered["scope"] == "cepi"


@pytest.mark.parametrize(
    "address",
    [
        "javascript:alert(1)",
        "javascript://localhost/%0aalert(1)",
        "data:text/html,hi",
        "http://evil.example/callback",
        "http://localhost.evil.example/callback",
        "http://localhost@evil.example/callback",
        "https://claude.ai@evil.example/callback",
        "https://claude.ai/callback#part",
        "https://claude.ai/" + "x" * 500,
    ],
)
def test_unsafe_return_addresses_cannot_be_registered(web: TestClient, address: str) -> None:
    response = web.post("/register", json={"client_name": "X", "redirect_uris": [address]})
    assert response.status_code == 400
    assert response.json()["error"] == "invalid_redirect_uri"
    assert count(OAuthClient) == 0


def test_registering_clears_out_apps_nobody_uses(web: TestClient, ana: User) -> None:
    connected = connect(web, ana)["client_id"]
    register(web, name="Never allowed")
    change(OAuthClient, last_used_at=ago(days=91))
    newest = register(web)
    with db.new_session() as s:
        assert set(s.scalars(select(OAuthClient.id))) == {connected, newest}


# --- the authorize page ---------------------------------------------------------------------------


def test_the_port_of_a_localhost_address_does_not_matter(web: TestClient, ana: User) -> None:
    client_id = register(web, "http://localhost:3118/callback")
    other_port = "http://localhost:49152/callback"
    back = answer(web, ana, client_id, redirect_uri=other_port)
    assert back.startswith(f"{other_port}?code=")
    code = query_of(back)["code"]
    assert exchange(web, client_id, code, redirect_uri=other_port).status_code == 200


@pytest.mark.parametrize(
    ("registered", "asked"),
    [
        (CALLBACK, "http://localhost:3118/other"),
        (CALLBACK, "http://localhost:3118/callback?x=1"),
        (CALLBACK, "http://127.0.0.1:3118/callback"),
        (CALLBACK, "https://localhost:3118/callback"),
        (CALLBACK, "http://localhost:3118@evil.example/callback"),
        (CALLBACK, "http://evil.example/callback"),
        ("https://claude.ai/api/mcp/auth_callback", "https://claude.ai/api/mcp/auth_callback/"),
        ("https://claude.ai/api/mcp/auth_callback", "https://claude.ai:8443/api/mcp/auth_callback"),
        ("https://claude.ai/api/mcp/auth_callback", "https://evil.example/api/mcp/auth_callback"),
    ],
)
def test_unknown_return_addresses_are_refused(web, registered: str, asked: str) -> None:
    response = authorize(web, register(web, registered), redirect_uri=asked)
    assert response.status_code == 400  # and the browser is sent nowhere
    assert "location" not in response.headers


def test_unknown_apps_are_refused(web: TestClient) -> None:
    response = authorize(web, "nobody")
    assert response.status_code == 400
    assert "location" not in response.headers


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"code_challenge": None}, "invalid_request"),  # no PKCE
        ({"code_challenge_method": "plain"}, "invalid_request"),
        ({"response_type": "token"}, "unsupported_response_type"),
        ({"resource": "https://other.example/mcp"}, "invalid_target"),
        ({"scope": "everything"}, "invalid_scope"),
        ({"state": "x" * 3000}, "invalid_request"),
    ],
)
def test_wrong_requests_go_back_to_the_app(web, changes: dict, error: str) -> None:
    response = authorize(web, register(web), **changes)
    assert response.status_code == 302
    location = response.headers["location"]
    assert location.startswith(CALLBACK)
    assert query_of(location)["error"] == error


# --- the question ---------------------------------------------------------------------------------


def test_the_question_says_who_asks_and_where_it_leads(web: TestClient, ana: User) -> None:
    browser = signed_in_client(ana)

    def ask(client_id: str, address: str) -> dict:
        location = authorize(web, client_id, redirect_uri=address).headers["location"]
        response = browser.get("/api/connect", params=query_of(location))
        assert response.status_code == 200
        return response.json()

    assert ask(register(web), CALLBACK) == {
        "name": "Claude Code",
        "return_host": "localhost",
        "on_this_computer": True,
    }
    hosted = "https://claude.ai/api/mcp/auth_callback"
    assert ask(register(web, hosted, name="Claude"), hosted) == {
        "name": "Claude",
        "return_host": "claude.ai",
        "on_this_computer": False,
    }
    assert count(OAuthCode) == 0  # asking gives nothing away


def test_only_a_signed_in_person_can_answer(web: TestClient) -> None:
    request = query_of(authorize(web, register(web)).headers["location"])["request"]
    assert web.get("/api/connect", params={"request": request}).status_code == 401
    answered = web.post("/api/connect", json={"request": request, "allow": True})
    assert answered.status_code == 401
    assert count(OAuthCode) == 0


def test_forged_and_old_requests_are_refused(web, ana: User, monkeypatch) -> None:
    request = query_of(authorize(web, register(web)).headers["location"])["request"]
    browser = signed_in_client(ana)
    body, _, mac = request.partition(".")
    for wrong in ("", "nonsense", f"{body[:-4]}AAAA.{mac}"):
        assert browser.get("/api/connect", params={"request": wrong}).status_code == 404
        answered = browser.post("/api/connect", json={"request": wrong, "allow": True})
        assert answered.status_code == 404

    monkeypatch.setattr(oauth, "REQUEST_MAX_AGE", -1)
    answered = browser.post("/api/connect", json={"request": request, "allow": True})
    assert answered.status_code == 404
    assert count(OAuthCode) == 0


def test_cancel_tells_the_app(web: TestClient, ana: User) -> None:
    back = answer(web, ana, register(web), allow=False)
    assert back.startswith(CALLBACK)
    assert query_of(back) == {"error": "access_denied", "state": "the-state"}
    assert count(OAuthCode) == 0


# --- the code -------------------------------------------------------------------------------------


def test_allow_gives_a_code_and_the_code_gives_tokens(web: TestClient, ana: User) -> None:
    client_id = register(web)
    back = query_of(answer(web, ana, client_id))
    assert back["state"] == "the-state"
    response = exchange(web, client_id, back["code"])
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    tokens = response.json()
    assert tokens["token_type"] == "Bearer"
    assert tokens["expires_in"] == 3600
    assert works(web, tokens["access_token"])


def test_a_code_works_once(web: TestClient, ana: User) -> None:
    client_id = register(web)
    code = query_of(answer(web, ana, client_id))["code"]
    assert exchange(web, client_id, code).status_code == 200
    again = exchange(web, client_id, code)
    assert (again.status_code, again.json()["error"]) == (400, "invalid_grant")


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"code_verifier": None}, "invalid_request"),
        ({"code_verifier": "someone-elses-verifier-0123456789-0123456789"}, "invalid_grant"),
        ({"redirect_uri": "http://localhost:1/callback"}, "invalid_request"),
        ({"code": "made-up"}, "invalid_grant"),
    ],
)
def test_a_code_needs_the_verifier_and_the_same_address(web, ana, changes, error) -> None:
    client_id = register(web)
    code = query_of(answer(web, ana, client_id))["code"]
    response = exchange(web, client_id, changes.pop("code", code), **changes)
    assert (response.status_code, response.json()["error"]) == (400, error)
    assert count(OAuthToken) == 0


def test_a_code_is_only_for_the_app_it_was_given_to(web: TestClient, ana: User) -> None:
    code = query_of(answer(web, ana, register(web)))["code"]
    response = exchange(web, register(web), code)
    assert (response.status_code, response.json()["error"]) == (400, "invalid_grant")


def test_a_code_expires(web: TestClient, ana: User) -> None:
    client_id = register(web)
    code = query_of(answer(web, ana, client_id))["code"]
    change(OAuthCode, expires_at=ago(seconds=1))
    response = exchange(web, client_id, code)
    assert (response.status_code, response.json()["error"]) == (400, "invalid_grant")


# --- tokens ---------------------------------------------------------------------------------------


def test_codes_and_tokens_are_stored_hashed(web: TestClient, ana: User) -> None:
    client_id = register(web)
    code = query_of(answer(web, ana, client_id))["code"]
    with db.new_session() as s:
        assert s.scalars(select(OAuthCode.id)).all() == [hash_token(code)]
    tokens = exchange(web, client_id, code).json()
    with db.new_session() as s:
        stored = dict(s.execute(select(OAuthToken.kind, OAuthToken.id)).all())
    assert stored == {
        "access": hash_token(tokens["access_token"]),
        "refresh": hash_token(tokens["refresh_token"]),
    }


def test_cookie_and_token_do_not_replace_each_other(web: TestClient, ana: User) -> None:
    browser = signed_in_client(ana)
    cookie = browser.cookies[SESSION_COOKIE]
    tokens = connect(web, ana)

    assert call_mcp(web, cookie, "tools/list").status_code == 401
    web.cookies.set(SESSION_COOKIE, cookie)
    assert call_mcp(web, None, "tools/list").status_code == 401
    web.cookies.clear()

    for token in (tokens["access_token"], tokens["refresh_token"]):
        api = TestClient(browser.app)
        assert api.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
        api.cookies.set(SESSION_COOKIE, token)
        assert api.get("/api/me").status_code == 401
    assert call_mcp(web, tokens["refresh_token"], "tools/list").status_code == 401


def test_an_access_token_expires_and_can_be_renewed(web: TestClient, ana: User) -> None:
    tokens = connect(web, ana)
    with db.new_session() as s:
        s.execute(
            update(OAuthToken).where(OAuthToken.kind == "access").values(expires_at=ago(seconds=1))
        )
        s.commit()
    expired = call_mcp(web, tokens["access_token"], "tools/list")
    assert expired.status_code == 401
    assert "resource_metadata=" in expired.headers["www-authenticate"]

    renewed = refresh(web, tokens["client_id"], tokens["refresh_token"])
    assert renewed.status_code == 200
    assert renewed.json()["refresh_token"] != tokens["refresh_token"]
    assert works(web, renewed.json()["access_token"])
    assert count(AppConnection) == 1


def test_two_sessions_can_renew_at_the_same_moment(web: TestClient, ana: User) -> None:
    tokens = connect(web, ana)
    both = [refresh(web, tokens["client_id"], tokens["refresh_token"]) for _ in range(2)]
    for response in both:
        assert response.status_code == 200
        assert works(web, response.json()["access_token"])
        again = refresh(web, tokens["client_id"], response.json()["refresh_token"])
        assert again.status_code == 200


def test_a_replaced_refresh_token_ends_the_connection_after_the_grace_minute(web, ana) -> None:
    tokens = connect(web, ana)
    renewed = refresh(web, tokens["client_id"], tokens["refresh_token"]).json()
    with db.new_session() as s:
        s.execute(
            update(OAuthToken)
            .where(OAuthToken.replaced_at.is_not(None))
            .values(replaced_at=ago(seconds=61))
        )
        s.commit()

    stolen = refresh(web, tokens["client_id"], tokens["refresh_token"])
    assert (stolen.status_code, stolen.json()["error"]) == (400, "invalid_grant")
    assert not works(web, renewed["access_token"])
    rest = refresh(web, tokens["client_id"], renewed["refresh_token"])
    assert (rest.status_code, rest.json()["error"]) == (400, "invalid_grant")
    assert count(AppConnection) == 0


def test_a_refresh_token_ends_after_90_days_without_use(web: TestClient, ana: User) -> None:
    tokens = connect(web, ana)
    with db.new_session() as s:
        expires_at = s.scalar(select(OAuthToken.expires_at).where(OAuthToken.kind == "refresh"))
    assert timedelta(days=89) < expires_at - datetime.now(UTC) <= timedelta(days=90)

    change(OAuthToken, expires_at=ago(seconds=1))
    response = refresh(web, tokens["client_id"], tokens["refresh_token"])
    assert (response.status_code, response.json()["error"]) == (400, "invalid_grant")
    assert signed_in_client(ana).get("/api/connected-apps").json()["apps"] == []


def test_a_refresh_token_is_only_for_its_app(web: TestClient, ana: User) -> None:
    tokens = connect(web, ana)
    response = refresh(web, register(web), tokens["refresh_token"])
    assert (response.status_code, response.json()["error"]) == (400, "invalid_grant")
    assert works(web, tokens["access_token"])


# --- ending access --------------------------------------------------------------------------------


def test_disconnect_ends_access_at_once(web: TestClient, ana: User) -> None:
    tokens = connect(web, ana)
    browser = signed_in_client(ana)
    listed = browser.get("/api/connected-apps").json()
    assert listed["mcp_url"] == "http://localhost/mcp"
    [app] = listed["apps"]
    assert app["name"] == "Claude Code"
    assert app["connected_at"] and app["last_used_at"]

    assert browser.delete(f"/api/connected-apps/{app['id']}").status_code == 204
    assert not works(web, tokens["access_token"])
    response = refresh(web, tokens["client_id"], tokens["refresh_token"])
    assert (response.status_code, response.json()["error"]) == (400, "invalid_grant")
    assert browser.get("/api/connected-apps").json()["apps"] == []
    assert browser.delete(f"/api/connected-apps/{app['id']}").status_code == 204

    # The app still knows its registration, and can ask again.
    assert works(web, connect(web, ana, tokens["client_id"])["access_token"])


def test_connected_apps_are_private(web: TestClient, ana: User, ben: User) -> None:
    tokens = connect(web, ana)
    [app] = signed_in_client(ana).get("/api/connected-apps").json()["apps"]
    other = signed_in_client(ben)
    assert other.get("/api/connected-apps").json()["apps"] == []
    other.delete(f"/api/connected-apps/{app['id']}")
    assert works(web, tokens["access_token"])
    assert web.get("/api/connected-apps").status_code == 401
    assert web.delete(f"/api/connected-apps/{app['id']}").status_code == 401


def test_removal_from_the_allowlist_ends_access(web, ana: User, allowlist: None) -> None:
    tokens = connect(web, ana)
    client_id = register(web)
    code = query_of(answer(web, ana, client_id))["code"]
    get_settings().allowed_emails = "ben@example.com"
    assert not works(web, tokens["access_token"])
    for response in (
        refresh(web, tokens["client_id"], tokens["refresh_token"]),
        exchange(web, client_id, code),
    ):
        assert (response.status_code, response.json()["error"]) == (400, "invalid_grant")


def test_signing_out_of_the_app_keeps_claude_connected(web: TestClient, ana: User) -> None:
    tokens = connect(web, ana)
    assert signed_in_client(ana).post("/api/auth/logout").status_code == 204
    assert works(web, tokens["access_token"])


def test_connecting_the_same_app_again_replaces_its_connection(web, ana: User) -> None:
    first = connect(web, ana)
    second = connect(web, ana, first["client_id"])
    assert not works(web, first["access_token"])
    assert works(web, second["access_token"])
    assert count(AppConnection) == 1


@pytest.mark.parametrize("which", ["access_token", "refresh_token"])
def test_an_app_can_sign_itself_out(web: TestClient, ana: User, which: str) -> None:
    tokens = connect(web, ana)
    form = {"client_id": tokens["client_id"], "token": tokens[which]}
    assert web.post("/revoke", data=form).status_code == 200
    assert not works(web, tokens["access_token"])
    assert count(AppConnection) == 0


def test_last_used_follows_the_calls(web: TestClient, ana: User) -> None:
    tokens = connect(web, ana)
    change(AppConnection, last_used_at=ago(days=3))
    works(web, tokens["access_token"])
    with db.new_session() as s:
        last_used_at = s.scalar(select(AppConnection.last_used_at))
    assert datetime.now(UTC) - last_used_at < timedelta(minutes=1)
