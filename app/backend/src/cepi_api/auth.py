"""Sign-in with Google, server-side sessions, and the `current_user` dependency.

Flow (see docs/plans/recipe-gallery.md, Solution → Sign-in):
`/api/auth/google/login` keeps a random `state` and PKCE verifier in a short-lived signed cookie and
redirects to Google; Google redirects back to `/api/auth/google/callback`, which checks `state`,
gets the verified identity, applies the allowlist, finds or creates the user, and starts a session.
Then the browser goes back to the page in `next`, by default `/`. Any failure redirects there too,
with `?auth_error=<code>`, and creates nothing.
"""

import base64
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cepi_api.config import Settings, get_settings
from cepi_api.db import get_session
from cepi_api.google import GoogleClient, GoogleError, GoogleIdentity, get_google
from cepi_api.models import Household, User, UserSession

log = logging.getLogger(__name__)

router = APIRouter(prefix="/api")

SESSION_COOKIE = "cepi_session"
SESSION_LIFETIME = timedelta(days=30)
# Sliding expiry: a session used again after this long gets a fresh SESSION_LIFETIME.
SESSION_REFRESH_AFTER = timedelta(days=1)

STATE_COOKIE = "cepi_oauth_state"
STATE_COOKIE_PATH = "/api/auth/google"
STATE_MAX_AGE = 600  # seconds to finish choosing an account at Google
CALLBACK_PATH = "/api/auth/google/callback"
MAX_NEXT = 2500  # it travels in the state cookie, and browsers drop cookies over 4 KB

DbSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]
Google = Annotated[GoogleClient, Depends(get_google)]


# --- helpers -----------------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _mac(body: str, secret: str) -> str:
    return _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())


def sign(payload: dict[str, Any], secret: str) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    return f"{body}.{_mac(body, secret)}"


def unsign(value: str, secret: str, max_age: int) -> dict[str, Any] | None:
    """The payload of a value made by `sign`, or None if tampered with, malformed or too old."""
    body, _, mac = value.partition(".")
    if not body or not hmac.compare_digest(mac, _mac(body, secret)):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except ValueError:
        return None
    if not isinstance(payload, dict) or time.time() - payload.get("iat", 0) > max_age:
        return None
    return payload


def hash_token(token: str) -> str:
    """Sessions are stored under the SHA-256 of the cookie token: a leaked row isn't a cookie."""
    return hashlib.sha256(token.encode()).hexdigest()


def redirect_uri(settings: Settings) -> str:
    return settings.public_origin + CALLBACK_PATH


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.cookies_secure,
    )


def _clear_state_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        STATE_COOKIE,
        path=STATE_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=settings.cookies_secure,
    )


def _own_page(next_page: str) -> str:
    """The page to go to after signing in; `/` for anything that isn't a path on this site."""
    # Browsers read "//host" and "/\host" as another site, and skip control characters.
    own = re.fullmatch(r"/(?![/\\])[!-~]*", next_page) and len(next_page) <= MAX_NEXT
    return next_page if own else "/"


def _refuse(reason: str, settings: Settings, next_page: str = "/") -> RedirectResponse:
    """Back to the page, signed out, with an error code the frontend turns into a message."""
    separator = "&" if "?" in next_page else "?"
    url = f"{next_page}{separator}{urlencode({'auth_error': reason})}"
    response = RedirectResponse(url, status.HTTP_303_SEE_OTHER)
    _clear_state_cookie(response, settings)
    return response


def _upsert_user(db: Session, identity: GoogleIdentity) -> User:
    user = db.scalar(select(User).where(User.google_sub == identity.sub))
    if user is None:
        user = User(google_sub=identity.sub, email=identity.email, household=Household())
        db.add(user)
    user.email = identity.email
    user.name = identity.name
    user.picture_url = identity.picture
    user.last_login_at = _now()
    return user


def start_session(db: Session, user: User) -> str:
    """Create a session row for the user and return the token for the cookie (not committed)."""
    token = secrets.token_urlsafe(32)
    now = _now()
    db.add(
        UserSession(
            id=hash_token(token),
            user=user,
            created_at=now,
            last_seen_at=now,
            expires_at=now + SESSION_LIFETIME,
        )
    )
    return token


# --- dependencies ------------------------------------------------------------------------------


def current_session(
    request: Request, response: Response, db: DbSession, settings: AppSettings
) -> UserSession:
    """The signed-in browser's session; 401 if there is none or it expired."""
    not_signed_in = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise not_signed_in
    session = db.get(UserSession, hash_token(token))
    if session is None:
        raise not_signed_in
    now = _now()
    if session.expires_at <= now:
        db.delete(session)
        db.commit()
        raise not_signed_in
    if now - session.last_seen_at >= SESSION_REFRESH_AFTER:
        session.last_seen_at = now
        session.expires_at = now + SESSION_LIFETIME
        db.commit()
        _set_session_cookie(response, token, settings)
    return session


def current_user(session: Annotated[UserSession, Depends(current_session)]) -> User:
    return session.user


CurrentUser = Annotated[User, Depends(current_user)]


# --- routes ------------------------------------------------------------------------------------


class Me(BaseModel):
    id: uuid.UUID
    email: str
    name: str | None
    picture_url: str | None


@router.get("/auth/google/login")
def google_login(
    settings: AppSettings,
    google: Google,
    next_page: Annotated[str, Query(alias="next")] = "/",
) -> RedirectResponse:
    next_page = _own_page(next_page)
    if not settings.google_configured:
        return _refuse("not_configured", settings, next_page)
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    url = google.authorization_url(
        state=state, code_challenge=challenge, redirect_uri=redirect_uri(settings)
    )
    saved = {"state": state, "verifier": verifier, "next": next_page, "iat": int(time.time())}
    response = RedirectResponse(url, status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        STATE_COOKIE,
        sign(saved, settings.session_secret),
        max_age=STATE_MAX_AGE,
        path=STATE_COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=settings.cookies_secure,
    )
    return response


@router.get("/auth/google/callback")
def google_callback(
    request: Request,
    db: DbSession,
    settings: AppSettings,
    google: Google,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    if not settings.google_configured:
        return _refuse("not_configured", settings)
    saved = unsign(request.cookies.get(STATE_COOKIE, ""), settings.session_secret, STATE_MAX_AGE)
    next_page = str((saved or {}).get("next", "/"))
    if error:
        log.info("Google sign-in returned error=%s", error)
        reason = "cancelled" if error == "access_denied" else "google"
        return _refuse(reason, settings, next_page)

    if not saved or not state or not hmac.compare_digest(str(saved.get("state")), state):
        return _refuse("state", settings, next_page)
    if not code:
        return _refuse("google", settings, next_page)

    try:
        identity = google.fetch_identity(
            code=code, code_verifier=str(saved["verifier"]), redirect_uri=redirect_uri(settings)
        )
    except GoogleError as failure:
        log.warning("Google sign-in failed: %s", failure)
        return _refuse("google", settings, next_page)

    if not identity.email_verified:
        return _refuse("unverified", settings, next_page)
    if identity.email.lower() not in settings.allowed_email_set:
        log.info("Refused sign-in of %s: not in ALLOWED_EMAILS", identity.email)
        return _refuse("not_invited", settings, next_page)

    # A new sign-in in this browser replaces its old session.
    if old := request.cookies.get(SESSION_COOKIE):
        db.execute(delete(UserSession).where(UserSession.id == hash_token(old)))
    user = _upsert_user(db, identity)
    token = start_session(db, user)
    try:
        db.commit()
    except IntegrityError:
        # The email belongs to another user row (a different Google account had it before).
        db.rollback()
        log.warning("Refused sign-in of %s: email already used by another user", identity.email)
        return _refuse("conflict", settings, next_page)

    response = RedirectResponse(next_page, status.HTTP_303_SEE_OTHER)
    _clear_state_cookie(response, settings)
    _set_session_cookie(response, token, settings)
    return response


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, db: DbSession, settings: AppSettings) -> Response:
    if token := request.cookies.get(SESSION_COOKIE):
        db.execute(delete(UserSession).where(UserSession.id == hash_token(token)))
        db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        SESSION_COOKIE, path="/", httponly=True, samesite="lax", secure=settings.cookies_secure
    )
    return response


@router.get("/me")
def me(user: CurrentUser) -> Me:
    return Me(id=user.id, email=user.email, name=user.name, picture_url=user.picture_url)
