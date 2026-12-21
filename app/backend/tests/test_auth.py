"""Sign-in with Google, sessions and /api/me. Google is faked: no test calls Google."""

import base64
import hashlib
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from cepi_api import db
from cepi_api.auth import SESSION_COOKIE, STATE_COOKIE, hash_token, sign
from cepi_api.config import Settings, get_settings
from cepi_api.google import AUTHORIZATION_ENDPOINT, GoogleClient, GoogleError, GoogleIdentity
from cepi_api.google import get_google as real_get_google
from cepi_api.main import app
from cepi_api.models import User, UserSession

ANA = GoogleIdentity(
    sub="google-sub-ana",
    email="ana@example.com",
    email_verified=True,
    name="Ana Kovač",
    picture="https://lh3.googleusercontent.com/a/ana",
)


class FakeGoogle(GoogleClient):
    """The real authorization URL; the code exchange returns `identity` (or raises `error`)."""

    def __init__(self) -> None:
        super().__init__("test-client-id.apps.googleusercontent.com", "test-client-secret")
        self.identity: GoogleIdentity = ANA
        self.error: GoogleError | None = None
        self.calls: list[dict[str, str]] = []

    def fetch_identity(self, *, code: str, code_verifier: str, redirect_uri: str) -> GoogleIdentity:
        self.calls.append(
            {"code": code, "code_verifier": code_verifier, "redirect_uri": redirect_uri}
        )
        if self.error:
            raise self.error
        return self.identity


@pytest.fixture
def google() -> Iterator[FakeGoogle]:
    fake = FakeGoogle()
    app.dependency_overrides[real_get_google] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def client(google: FakeGoogle) -> TestClient:
    return TestClient(app, follow_redirects=False)


def db_session() -> Session:
    return db._session_factory()()


def count(model: type) -> int:
    with db_session() as s:
        return s.scalar(select(func.count()).select_from(model)) or 0


def start_login(client: TestClient) -> dict[str, str]:
    """Follow /login to the Google redirect; return its query parameters."""
    response = client.get("/api/auth/google/login")
    assert response.status_code == 303
    location = response.headers["location"]
    assert location.startswith(AUTHORIZATION_ENDPOINT + "?")
    return {k: v[0] for k, v in parse_qs(urlsplit(location).query).items()}


def sign_in(client: TestClient, google: FakeGoogle, identity: GoogleIdentity = ANA):
    """The whole round trip; returns the callback's response."""
    google.identity = identity
    params = start_login(client)
    return client.get(
        "/api/auth/google/callback", params={"code": "auth-code", "state": params["state"]}
    )


def refused_with(response, reason: str) -> None:
    assert response.status_code == 303
    assert response.headers["location"] == f"/?auth_error={reason}"
    assert SESSION_COOKIE not in response.cookies


# --- login -------------------------------------------------------------------------------------


def test_login_redirects_to_google_with_state_and_pkce(client: TestClient, google) -> None:
    params = start_login(client)
    assert params["client_id"] == "test-client-id.apps.googleusercontent.com"
    assert params["redirect_uri"] == "http://localhost/api/auth/google/callback"
    assert params["response_type"] == "code"
    assert params["scope"] == "openid email profile"
    assert params["code_challenge_method"] == "S256"
    assert len(params["state"]) >= 32
    assert client.cookies.get(STATE_COOKIE)

    client.get("/api/auth/google/callback", params={"code": "c", "state": params["state"]})
    verifier = google.calls[0]["code_verifier"]
    digest = hashlib.sha256(verifier.encode()).digest()
    assert base64.urlsafe_b64encode(digest).rstrip(b"=").decode() == params["code_challenge"]
    assert google.calls[0]["redirect_uri"] == params["redirect_uri"]


def test_login_without_google_settings_explains(client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(google_client_id="")
    refused_with(client.get("/api/auth/google/login"), "not_configured")


# --- callback: success -------------------------------------------------------------------------


def test_first_sign_in_creates_the_user_and_a_session(client: TestClient, google) -> None:
    response = sign_in(client, google)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    set_cookie = response.headers.get_list("set-cookie")
    session_cookie = next(c for c in set_cookie if c.startswith(f"{SESSION_COOKIE}="))
    assert "HttpOnly" in session_cookie
    assert "SameSite=lax" in session_cookie
    assert "Secure" not in session_cookie  # plain http in tests; https turns it on
    assert any(c.startswith(f'{STATE_COOKIE}=""') for c in set_cookie)  # state cookie cleared

    with db_session() as s:
        user = s.scalars(select(User)).one()
        assert (user.google_sub, user.email, user.name) == (ANA.sub, ANA.email, ANA.name)
        assert user.picture_url == ANA.picture
        session = s.scalars(select(UserSession)).one()
        token = client.cookies[SESSION_COOKIE]
        assert session.id == hash_token(token) != token  # only the hash is stored
        assert session.user_id == user.id
        assert session.expires_at - datetime.now(UTC) > timedelta(days=29)

    me = client.get("/api/me")
    assert me.status_code == 200
    assert me.json() == {
        "id": str(user.id),
        "email": ANA.email,
        "name": ANA.name,
        "picture_url": ANA.picture,
    }


def test_next_sign_in_finds_the_same_user_and_updates_it(client: TestClient, google) -> None:
    sign_in(client, google)
    first_id = client.get("/api/me").json()["id"]

    renamed = GoogleIdentity(
        sub=ANA.sub, email="ana@example.com", email_verified=True, name="Ana K.", picture=None
    )
    other_browser = TestClient(app, follow_redirects=False)
    sign_in(other_browser, google, renamed)

    me = other_browser.get("/api/me").json()
    assert me["id"] == first_id
    assert me["name"] == "Ana K."
    assert count(User) == 1
    assert count(UserSession) == 2  # one per browser
    assert client.get("/api/me").status_code == 200


def test_signing_in_again_in_the_same_browser_replaces_its_session(client, google) -> None:
    sign_in(client, google)
    sign_in(client, google)
    assert count(UserSession) == 1
    assert client.get("/api/me").status_code == 200


def test_allowlist_ignores_case(client: TestClient, google) -> None:
    shouty = GoogleIdentity(sub="google-sub-ben", email="BEN@Example.COM", email_verified=True)
    assert sign_in(client, google, shouty).headers["location"] == "/"


@pytest.mark.parametrize(
    ("asked", "page"),
    [
        ("/connect?request=abc.def", "/connect?request=abc.def"),
        ("/recipes/stew", "/recipes/stew"),
        ("https://evil.example/", "/"),
        ("//evil.example/", "/"),
        ("/\\evil.example/", "/"),
        ("/\t/evil.example/", "/"),
        ("/" + "x" * 3000, "/"),
    ],
)
def test_sign_in_returns_to_the_page_it_started_from(client, google, asked, page) -> None:
    def start() -> str:
        response = client.get("/api/auth/google/login", params={"next": asked})
        return parse_qs(urlsplit(response.headers["location"]).query)["state"][0]

    params = {"code": "auth-code", "state": start()}
    response = client.get("/api/auth/google/callback", params=params)
    assert response.headers["location"] == page

    # Also when it fails, so that the user can try again from there.
    params = {"error": "access_denied", "state": start()}
    response = client.get("/api/auth/google/callback", params=params)
    separator = "&" if "?" in page else "?"
    assert response.headers["location"] == f"{page}{separator}auth_error=cancelled"


# --- callback: refusals ------------------------------------------------------------------------


@pytest.mark.parametrize("tamper", ["wrong_state", "no_state", "no_cookie", "forged", "expired"])
def test_bad_state_is_refused(client: TestClient, google, tamper: str) -> None:
    state = start_login(client)["state"]
    params = {"code": "auth-code", "state": state}
    if tamper == "wrong_state":
        params["state"] = "not-the-state"
    elif tamper == "no_state":
        del params["state"]
    elif tamper == "no_cookie":
        client.cookies.clear()
    elif tamper == "forged":
        payload = {"state": state, "verifier": "x", "iat": 9_999_999_999}
        client.cookies.set(STATE_COOKIE, sign(payload, "someone-elses-secret"))
    elif tamper == "expired":
        client.cookies.clear()
        old = {"state": state, "verifier": "x", "iat": 1_000_000_000}
        client.cookies.set(STATE_COOKIE, sign(old, "test-session-secret"))

    refused_with(client.get("/api/auth/google/callback", params=params), "state")
    assert google.calls == []  # never exchanged the code
    assert count(User) == 0
    assert count(UserSession) == 0


def test_unverified_email_is_refused_and_no_user_created(client: TestClient, google) -> None:
    unverified = GoogleIdentity(sub="google-sub-x", email="ana@example.com", email_verified=False)
    refused_with(sign_in(client, google, unverified), "unverified")
    assert count(User) == 0
    assert count(UserSession) == 0


def test_email_not_on_the_allowlist_is_refused_and_no_user_created(client, google) -> None:
    stranger = GoogleIdentity(sub="google-sub-eve", email="eve@example.com", email_verified=True)
    refused_with(sign_in(client, google, stranger), "not_invited")
    assert count(User) == 0
    assert count(UserSession) == 0
    assert client.get("/api/me").status_code == 401


def test_empty_allowlist_lets_nobody_in(client: TestClient, google) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(allowed_emails="")
    refused_with(sign_in(client, google), "not_invited")
    assert count(User) == 0


def test_google_failure_is_refused(client: TestClient, google) -> None:
    google.error = GoogleError("invalid_grant")
    refused_with(sign_in(client, google), "google")
    assert count(User) == 0


@pytest.mark.parametrize(("error", "reason"), [("access_denied", "cancelled"), ("x", "google")])
def test_error_from_google_is_refused(client: TestClient, google, error, reason) -> None:
    state = start_login(client)["state"]
    response = client.get("/api/auth/google/callback", params={"error": error, "state": state})
    refused_with(response, reason)
    assert google.calls == []


def test_email_taken_by_another_google_account_is_refused(client: TestClient, google) -> None:
    sign_in(client, google)
    other_account = GoogleIdentity(sub="google-sub-new", email=ANA.email, email_verified=True)
    other_browser = TestClient(app, follow_redirects=False)
    refused_with(sign_in(other_browser, google, other_account), "conflict")
    assert count(User) == 1
    assert count(UserSession) == 1


# --- sessions ----------------------------------------------------------------------------------


def test_me_is_401_without_a_session(client: TestClient) -> None:
    assert client.get("/api/me").status_code == 401
    client.cookies.set(SESSION_COOKIE, "made-up-token")
    assert client.get("/api/me").status_code == 401


def test_sign_out_deletes_the_session(client: TestClient, google) -> None:
    sign_in(client, google)
    token = client.cookies[SESSION_COOKIE]

    response = client.post("/api/auth/logout")
    assert response.status_code == 204
    set_cookie = response.headers.get_list("set-cookie")
    assert any(c.startswith(f'{SESSION_COOKIE}=""') for c in set_cookie)
    assert count(UserSession) == 0
    assert count(User) == 1

    replay = TestClient(app)
    replay.cookies.set(SESSION_COOKIE, token)  # the old cookie is worthless now
    assert replay.get("/api/me").status_code == 401


def test_expired_session_is_refused_and_removed(client: TestClient, google) -> None:
    sign_in(client, google)
    with db_session() as s:
        s.execute(update(UserSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
        s.commit()
    assert client.get("/api/me").status_code == 401
    assert count(UserSession) == 0


def test_session_used_again_after_a_day_is_extended(client: TestClient, google) -> None:
    sign_in(client, google)
    two_days_ago = datetime.now(UTC) - timedelta(days=2)
    with db_session() as s:
        s.execute(
            update(UserSession).values(
                last_seen_at=two_days_ago, expires_at=two_days_ago + timedelta(days=30)
            )
        )
        s.commit()

    response = client.get("/api/me")
    assert response.status_code == 200
    assert SESSION_COOKIE in response.cookies  # cookie lifetime renewed too
    with db_session() as s:
        session = s.scalars(select(UserSession)).one()
        assert session.expires_at - datetime.now(UTC) > timedelta(days=29)

    # Used again within the day: nothing to write.
    assert SESSION_COOKIE not in client.get("/api/me").cookies
