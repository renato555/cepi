"""The real GoogleClient, without the network: the token endpoint is stubbed and ID tokens are
signed with a local key that stands in for Google's published keys."""

import time
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from cepi_api import google
from cepi_api.google import GoogleClient, GoogleError, identity_from_claims

CLIENT_ID = "test-client-id.apps.googleusercontent.com"
GOOGLE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def id_token(key=GOOGLE_KEY, **overrides: Any) -> str:
    now = int(time.time())
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "1234567890",
        "email": "ana@example.com",
        "email_verified": True,
        "name": "Ana Kovač",
        "picture": "https://lh3.googleusercontent.com/a/ana",
        "iat": now,
        "exp": now + 3600,
    } | overrides
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})


@pytest.fixture
def token_endpoint(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Stub Google's token endpoint and signing keys; `answer` is what the endpoint returns."""
    seen: dict[str, Any] = {"answer": (200, {"id_token": id_token()})}

    def fake_post(url: str, data: dict[str, str], timeout: float) -> SimpleNamespace:
        seen["url"], seen["data"] = url, data
        status, body = seen["answer"]
        return SimpleNamespace(status_code=status, json=lambda: body, text=str(body))

    jwks = SimpleNamespace(get_signing_key_from_jwt=lambda _: GOOGLE_KEY.public_key())
    monkeypatch.setattr(google.httpx2, "post", fake_post)
    monkeypatch.setattr(google, "_jwks", lambda: jwks)
    return seen


def fetch(client: GoogleClient | None = None):
    client = client or GoogleClient(CLIENT_ID, "secret")
    return client.fetch_identity(
        code="the-code", code_verifier="the-verifier", redirect_uri="http://x/cb"
    )


def test_authorization_url_asks_for_openid_email_profile() -> None:
    url = GoogleClient(CLIENT_ID, "secret").authorization_url(
        state="s", code_challenge="c", redirect_uri="http://localhost:5201/api/auth/google/callback"
    )
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    params = parse_qs(urlsplit(url).query)
    assert params["scope"] == ["openid email profile"]
    assert params["prompt"] == ["select_account"]
    assert params["redirect_uri"] == ["http://localhost:5201/api/auth/google/callback"]


def test_exchanges_the_code_and_returns_the_verified_identity(token_endpoint) -> None:
    identity = fetch()
    assert identity.sub == "1234567890"
    assert identity.email == "ana@example.com"
    assert identity.email_verified is True
    assert identity.name == "Ana Kovač"
    assert token_endpoint["url"] == "https://oauth2.googleapis.com/token"
    assert token_endpoint["data"] == {
        "code": "the-code",
        "client_id": CLIENT_ID,
        "client_secret": "secret",
        "redirect_uri": "http://x/cb",
        "grant_type": "authorization_code",
        "code_verifier": "the-verifier",
    }


@pytest.mark.parametrize(
    "token",
    [
        pytest.param(lambda: id_token(key=OTHER_KEY), id="bad-signature"),
        pytest.param(lambda: id_token(aud="someone-else"), id="wrong-audience"),
        pytest.param(lambda: id_token(iss="https://evil.example"), id="wrong-issuer"),
        pytest.param(lambda: id_token(exp=int(time.time()) - 3600), id="expired"),
        pytest.param(lambda: "not-a-jwt", id="garbage"),
    ],
)
def test_id_tokens_that_do_not_verify_are_rejected(token_endpoint, token) -> None:
    token_endpoint["answer"] = (200, {"id_token": token()})
    with pytest.raises(GoogleError):
        fetch()


@pytest.mark.parametrize("answer", [(400, {"error": "invalid_grant"}), (200, {})])
def test_token_endpoint_errors_are_google_errors(token_endpoint, answer) -> None:
    token_endpoint["answer"] = answer
    with pytest.raises(GoogleError):
        fetch()


def test_email_verified_may_be_a_string() -> None:
    claims = {"sub": "1", "email": "a@b.c", "email_verified": "true"}
    assert identity_from_claims(claims).email_verified is True
    assert identity_from_claims(claims | {"email_verified": "false"}).email_verified is False
    assert identity_from_claims({"sub": "1", "email": "a@b.c"}).email_verified is False
