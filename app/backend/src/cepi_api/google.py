"""Google sign-in: the OAuth 2.0 / OpenID Connect code flow with PKCE, server side.

`GoogleClient` is the only code that talks to Google. Routes get it through the `get_google`
dependency, so tests replace it with a fake and never call Google.
"""

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any
from urllib.parse import urlencode

import httpx2
import jwt
from fastapi import Depends

from cepi_api.config import Settings, get_settings

AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
JWKS_URI = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
SCOPES = "openid email profile"


class GoogleError(Exception):
    """Google refused the code, could not be reached, or sent an ID token that doesn't verify."""


@dataclass(frozen=True)
class GoogleIdentity:
    """Who signed in, from the verified ID token."""

    sub: str
    email: str
    email_verified: bool
    name: str | None = None
    picture: str | None = None


@lru_cache
def _jwks() -> jwt.PyJWKClient:
    # Caches Google's signing keys; fetches again when a token names a key it doesn't know.
    return jwt.PyJWKClient(JWKS_URI, cache_keys=True, timeout=10)


class GoogleClient:
    def __init__(self, client_id: str, client_secret: str) -> None:
        self.client_id = client_id
        self.client_secret = client_secret

    def authorization_url(self, *, state: str, code_challenge: str, redirect_uri: str) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": SCOPES,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
        return f"{AUTHORIZATION_ENDPOINT}?{urlencode(params)}"

    def fetch_identity(self, *, code: str, code_verifier: str, redirect_uri: str) -> GoogleIdentity:
        """Exchange the authorization code for tokens and verify the ID token."""
        try:
            response = httpx2.post(
                TOKEN_ENDPOINT,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                    "code_verifier": code_verifier,
                },
                timeout=10,
            )
        except httpx2.HTTPError as error:
            raise GoogleError(f"token endpoint unreachable: {error}") from error
        if response.status_code != 200:
            raise GoogleError(f"token endpoint answered {response.status_code}: {response.text}")
        id_token = response.json().get("id_token")
        if not id_token:
            raise GoogleError("token response has no id_token")
        return identity_from_claims(self._verify(id_token))

    def _verify(self, id_token: str) -> dict[str, Any]:
        """Signature (Google's published keys), audience, issuer and expiry."""
        try:
            key = _jwks().get_signing_key_from_jwt(id_token)
            return jwt.decode(
                id_token,
                key,
                algorithms=["RS256"],
                audience=self.client_id,
                issuer=ISSUERS,
                options={"require": ["sub", "aud", "iss", "exp", "iat"]},
                leeway=30,
            )
        except (jwt.PyJWKClientError, jwt.InvalidTokenError) as error:
            raise GoogleError(f"ID token rejected: {error}") from error


def identity_from_claims(claims: dict[str, Any]) -> GoogleIdentity:
    if not claims.get("sub") or not claims.get("email"):
        raise GoogleError("ID token lacks sub or email")
    return GoogleIdentity(
        sub=str(claims["sub"]),
        email=str(claims["email"]),
        email_verified=claims.get("email_verified") in (True, "true"),
        name=claims.get("name"),
        picture=claims.get("picture"),
    )


def get_google(settings: Annotated[Settings, Depends(get_settings)]) -> GoogleClient:
    """FastAPI dependency; tests override it."""
    return GoogleClient(settings.google_client_id, settings.google_client_secret)
