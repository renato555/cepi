"""Request limits: what they count, whom they count, and what a refusal leaves alone."""

import logging

import pytest
from fastapi.testclient import TestClient
from helpers import (
    CALLBACK,
    FakeGoogle,
    image_file,
    make_recipe,
    query_of,
    refusal,
    register,
    signed_in_client,
    token_of,
)
from sqlalchemy import func, select
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from cepi_api import db, limits, saving
from cepi_api.auth import SESSION_COOKIE
from cepi_api.config import get_settings
from cepi_api.limits import (
    APP_REGISTRATIONS,
    PHOTO_UPLOADS,
    SIGN_IN_RETURNS,
    SIGN_IN_STARTS,
    Limit,
)
from cepi_api.main import app
from cepi_api.models import OAuthClient, User

HOME, OFFICE = "93.184.216.34", "8.8.8.8"
PROXY = "10.0.0.2"


class Clock:
    now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    clock = Clock()
    monkeypatch.setattr(limits, "_now", clock)
    return clock


def at(address: str, *, trusted: str = "127.0.0.1") -> TestClient:
    """A browser or a proxy at an address, reaching CEPI the way uvicorn runs it."""
    behind = ProxyHeadersMiddleware(app, trusted_hosts=trusted)
    return TestClient(
        behind, base_url="http://localhost", client=(address, 50000), follow_redirects=False
    )


def use_up(limit: Limit, key: str) -> None:
    for _ in range(limit.times):
        assert limit.hit(key) is None


def try_to_register(client: TestClient, **headers: str):
    body = {"client_name": "Claude Code", "redirect_uris": [CALLBACK]}
    return client.post("/register", json=body, headers=headers)


def registered_apps() -> int:
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(OAuthClient)) or 0


# --- the limiter ----------------------------------------------------------------------------------


def test_a_limit_starts_again_when_its_time_has_passed(clock: Clock) -> None:
    limit = Limit(2, 60)
    assert limit.hit("a") is None
    clock.now += 20.5
    assert limit.hit("a") is None
    assert limit.hit("a") == 40
    assert limit.hit("b") is None
    clock.now += 39.4
    assert limit.hit("a") == 1
    clock.now += 0.1
    assert [limit.hit("a"), limit.hit("a"), limit.hit("a")] == [None, None, 60]


def test_a_limit_forgets_old_keys_and_never_holds_too_many(
    clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(limits, "MAX_KEYS", 3)
    limit = Limit(1, 60)
    for key in "abcd":
        assert limit.hit(key) is None
        clock.now += 1
    assert len(limit) == 3
    assert limit.hit("d") is not None
    clock.now += 60
    assert limit.hit("e") is None
    assert len(limit) == 1


# --- registering apps -----------------------------------------------------------------------------


def test_too_many_registrations_are_refused_and_write_nothing(
    web: TestClient, clock: Clock
) -> None:
    client = at(HOME)
    for _ in range(APP_REGISTRATIONS.times):
        register(client)
    clock.now += 600
    refused = try_to_register(client)
    assert refused.status_code == 429
    assert refused.headers["retry-after"] == "3000"
    assert refused.headers["access-control-allow-origin"] == "*"
    assert refused.json()["error"] == "temporarily_unavailable"
    assert registered_apps() == APP_REGISTRATIONS.times

    register(at(OFFICE))
    clock.now += 3000
    register(client)


def test_only_registering_counts(web: TestClient) -> None:
    client = at(HOME)
    use_up(APP_REGISTRATIONS, HOME)
    assert client.get("/.well-known/oauth-authorization-server").status_code == 200
    preflight = {"Origin": "https://app.example", "Access-Control-Request-Method": "POST"}
    assert client.options("/register", headers=preflight).status_code == 200


# --- whose address it is --------------------------------------------------------------------------


def test_nobody_gets_around_a_limit_by_sending_the_header(web: TestClient) -> None:
    use_up(APP_REGISTRATIONS, HOME)
    # Straight to the backend, and through a proxy that adds to what came.
    assert try_to_register(at(HOME), **{"X-Forwarded-For": OFFICE}).status_code == 429
    proxy = at(PROXY, trusted=PROXY)
    assert try_to_register(proxy, **{"X-Forwarded-For": f"1.1.1.1, {HOME}"}).status_code == 429


def test_visitors_behind_a_trusted_proxy_count_apart(
    web: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    proxy = at(PROXY, trusted=PROXY)
    use_up(APP_REGISTRATIONS, HOME)
    assert try_to_register(proxy, **{"X-Forwarded-For": HOME}).status_code == 429
    assert try_to_register(proxy, **{"X-Forwarded-For": OFFICE}).status_code == 201
    assert "FORWARDED_ALLOW_IPS" not in caplog.text


def test_a_proxy_that_is_not_trusted_is_logged_once(
    web: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    proxy = at(PROXY)
    with caplog.at_level(logging.WARNING):
        for address in (HOME, OFFICE):
            try_to_register(proxy, **{"X-Forwarded-For": address})
    assert caplog.text.count("FORWARDED_ALLOW_IPS") == 1
    assert HOME not in caplog.text


def test_a_public_cepi_that_gets_no_addresses_logs_it(
    web: TestClient, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    try_to_register(at("127.0.0.1"))
    assert "FORWARDED_ALLOW_IPS" not in caplog.text
    monkeypatch.setattr(get_settings(), "cepi_public_url", "https://cepi.example")
    try_to_register(at("127.0.0.1"))
    assert "FORWARDED_ALLOW_IPS" in caplog.text


@pytest.mark.parametrize(
    ("one", "other", "same"),
    [
        ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", True),
        ("2001:db8:1:2::1", "2001:db8:1:3::1", False),
        ("::ffff:93.184.216.34", HOME, True),
        ("::ffff:93.184.216.34", "::ffff:8.8.8.8", False),
    ],
)
def test_ipv6_counts_by_its_64(web: TestClient, one: str, other: str, same: bool) -> None:
    for _ in range(APP_REGISTRATIONS.times):
        assert try_to_register(at(one)).status_code == 201
    assert try_to_register(at(other)).status_code == (429 if same else 201)


# --- signing in -----------------------------------------------------------------------------------


def test_too_many_sign_ins_go_back_to_the_page(google: FakeGoogle, clock: Clock) -> None:
    client = at(HOME)
    login = "/api/auth/google/login?next=/recipes/stew-k3v9x2"
    # With and without an invite link, they count together.
    for _ in range(SIGN_IN_STARTS.times // 2):
        assert "accounts.google.com" in client.get(login).headers["location"]
        form = {"invite": "a-token"}
        sent = client.post("/api/auth/google/login", data=form)
        assert "accounts.google.com" in sent.headers["location"]

    refused = client.get(login)
    assert refused.status_code == 303
    assert refused.headers["location"] == "/recipes/stew-k3v9x2?auth_error=too_many_sign_ins"
    refused = client.post("/api/auth/google/login", data={"invite": "a-token"})
    assert refused.headers["location"] == "/invite?auth_error=too_many_sign_ins#a-token"

    assert "accounts.google.com" in at(OFFICE).get(login).headers["location"]
    clock.now += SIGN_IN_STARTS.seconds
    assert "accounts.google.com" in client.get(login).headers["location"]


def test_whoever_started_the_last_sign_in_can_finish_it(google: FakeGoogle) -> None:
    client = at(HOME)
    for _ in range(SIGN_IN_STARTS.times):
        state = query_of(client.get("/api/auth/google/login").headers["location"])["state"]
    done = client.get("/api/auth/google/callback", params={"code": "c", "state": state})
    assert done.headers["location"] == "/"
    assert SESSION_COOKIE in done.cookies


def test_a_refused_return_does_not_ask_google_or_use_the_invite_link(
    google: FakeGoogle, clock: Clock, ana: User
) -> None:
    google.identity = google.identity.__class__("sub-eve", "eve@example.com", True, "Eve", None)
    token = token_of(signed_in_client(ana).post("/api/invite-links").json()["link"])
    client = at(HOME)

    def come_back():
        sent = client.post("/api/auth/google/login", data={"invite": token})
        state = query_of(sent.headers["location"])["state"]
        return client.get("/api/auth/google/callback", params={"code": "c", "state": state})

    use_up(SIGN_IN_RETURNS, HOME)
    refused = come_back()
    assert refused.status_code == 303
    assert refused.headers["location"] == f"/invite?auth_error=too_many_sign_ins#{token}"
    assert SESSION_COOKIE not in refused.cookies
    assert google.calls == []

    clock.now += SIGN_IN_RETURNS.seconds
    assert SESSION_COOKIE in come_back().cookies


# --- uploading photos -----------------------------------------------------------------------------


def test_too_many_uploads_are_refused_before_the_photo_is_processed(
    ana: User, ben: User, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = signed_in_client(ana)
    url = f"/api/recipes/{make_recipe(ana, 'stew').id}/image"
    assert client.put(url, content=image_file()).status_code == 204
    before = client.get(url).content
    for _ in range(PHOTO_UPLOADS.times - 1):
        PHOTO_UPLOADS.hit(str(ana.id))

    clock.now += 60
    with monkeypatch.context() as patch:
        patch.setattr(saving, "prepare_photo", lambda _upload: pytest.fail("processed it"))
        refused = client.put(url, content=image_file("PNG", "blue"))
    assert (refused.status_code, refused.json()) == (429, refusal("too_many_uploads"))
    assert refused.headers["retry-after"] == str(PHOTO_UPLOADS.seconds - 60)
    assert client.get(url).content == before

    bens = f"/api/recipes/{make_recipe(ben, 'soup').id}/image"
    assert signed_in_client(ben).put(bens, content=image_file()).status_code == 204
    clock.now += PHOTO_UPLOADS.seconds
    assert client.put(url, content=image_file()).status_code == 204
