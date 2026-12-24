"""Sign-in with Google, server-side sessions, and the `current_user` dependency.

Flow (see docs/plans/recipe-gallery.md, Solution → Sign-in):
`/api/auth/google/login` keeps a random `state` and PKCE verifier in a short-lived signed cookie and
redirects to Google; Google redirects back to `/api/auth/google/callback`, which checks `state`,
gets the verified identity, checks who may come in (`access`), finds or creates the user, and starts
a session. Someone who comes from an invite link brings its token along in that cookie; it is used
only here, and only when they couldn't come in without it.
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

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cepi_api import invite_links, limits
from cepi_api.access import has_access, hash_token, may_enter
from cepi_api.config import Settings, get_settings
from cepi_api.db import get_session
from cepi_api.google import GoogleClient, GoogleError, GoogleIdentity, get_google
from cepi_api.language import DEFAULT_LANGUAGE, LANGUAGES, Language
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


def forget_session(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path="/", httponly=True, samesite="lax", secure=settings.cookies_secure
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


def _refuse(
    reason: str, settings: Settings, next_page: str = "/", invite: str | None = None
) -> RedirectResponse:
    """Back to the page, signed out, with an error code the frontend turns into a message."""
    # The link's page finds its token after the #.
    next_page, _, token = (invite_links.page_of(invite) if invite else next_page).partition("#")
    separator = "&" if "?" in next_page else "?"
    url = f"{next_page}{separator}{urlencode({'auth_error': reason})}"
    if token:
        url += f"#{token}"
    response = RedirectResponse(url, status.HTTP_303_SEE_OTHER)
    _clear_state_cookie(response, settings)
    return response


def _upsert_user(db: Session, identity: GoogleIdentity, language: Language) -> User:
    """`language` is for a new account: the one the visitor saw."""
    user = db.scalar(select(User).where(User.google_sub == identity.sub))
    if user is None:
        user = User(
            google_sub=identity.sub,
            email=identity.email,
            household=Household(),
            language=language,
        )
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
    if not has_access(session.user, settings):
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


def maybe_user(
    request: Request, response: Response, db: DbSession, settings: AppSettings
) -> User | None:
    """For what visitors can open too."""
    try:
        return current_session(request, response, db, settings).user
    except HTTPException:
        return None


MaybeUser = Annotated[User | None, Depends(maybe_user)]


# --- routes ------------------------------------------------------------------------------------


class Me(BaseModel):
    id: uuid.UUID
    email: str
    name: str | None
    picture_url: str | None
    language: Language


@router.get("/auth/google/login")
def google_login(
    request: Request,
    settings: AppSettings,
    google: Google,
    next_page: Annotated[str, Query(alias="next")] = "/",
    language: Annotated[str, Query(description="The one the page is in.")] = DEFAULT_LANGUAGE,
) -> RedirectResponse:
    return _to_google(request, settings, google, language, _own_page(next_page))


@router.post("/auth/google/login")
def google_login_with_invite(
    request: Request,
    settings: AppSettings,
    google: Google,
    invite: Annotated[str, Form(max_length=100)],
    language: Annotated[str, Form(description="The one the page is in.")] = DEFAULT_LANGUAGE,
) -> RedirectResponse:
    """From an invite link's page. A form, because the token must not be in an address."""
    return _to_google(request, settings, google, language, invite_links.PAGE, invite)


def _to_google(
    request: Request,
    settings: Settings,
    google: GoogleClient,
    language: str,
    next_page: str,
    invite: str | None = None,
) -> RedirectResponse:
    if limits.SIGN_IN_STARTS.hit(limits.visitor(request)):
        return _refuse("too_many_sign_ins", settings, next_page, invite)
    if not settings.google_configured:
        return _refuse("not_configured", settings, next_page, invite)
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    url = google.authorization_url(
        state=state, code_challenge=challenge, redirect_uri=redirect_uri(settings)
    )
    saved = {
        "state": state,
        "verifier": verifier,
        "next": next_page,
        # Nothing that is sent along may keep someone from signing in.
        "language": language if language in LANGUAGES else DEFAULT_LANGUAGE,
        "iat": int(time.time()),
    }
    if invite:
        saved["invite"] = invite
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
    invite = (saved or {}).get("invite")
    if limits.SIGN_IN_RETURNS.hit(limits.visitor(request)):
        return _refuse("too_many_sign_ins", settings, next_page, invite)
    if error:
        log.info("Google sign-in returned error=%s", error)
        reason = "cancelled" if error == "access_denied" else "google"
        return _refuse(reason, settings, next_page, invite)

    if not saved or not state or not hmac.compare_digest(str(saved.get("state")), state):
        return _refuse("state", settings, next_page, invite)
    if not code:
        return _refuse("google", settings, next_page, invite)

    try:
        identity = google.fetch_identity(
            code=code, code_verifier=str(saved["verifier"]), redirect_uri=redirect_uri(settings)
        )
    except GoogleError as failure:
        log.warning("Google sign-in failed: %s", failure)
        return _refuse("google", settings, next_page, invite)

    if not identity.email_verified:
        return _refuse("unverified", settings, next_page, invite)
    known = db.scalar(select(User).where(User.google_sub == identity.sub))
    allowed = may_enter(identity.email, known.let_in_at if known else None, settings)
    try:
        used = invite_links.use(db, invite, settings) if invite and not allowed else None
        if not allowed and used is None:
            db.rollback()
            log.info("Refused a sign-in: no access, and no invite link that works")
            return _refuse("not_invited", settings, next_page, invite)

        # A new sign-in in this browser replaces its old session.
        if old := request.cookies.get(SESSION_COOKIE):
            db.execute(delete(UserSession).where(UserSession.id == hash_token(old)))
        user = _upsert_user(db, identity, saved.get("language", DEFAULT_LANGUAGE))
        if used is not None:
            user.let_in_at = _now()
            user.invited_by_id = used.made_by_id
            db.flush()
            next_page = invite_links.page_after(invite_links.invite(db, used, user))
        elif invite:
            # Not used: the page says so, or asks about the household.
            next_page = invite_links.page_of(invite)
        token = start_session(db, user)
        db.commit()
    except IntegrityError:
        # The email belongs to another user row (a different Google account had it before).
        db.rollback()
        log.warning("Refused a sign-in: email already used by another user")
        return _refuse("conflict", settings, next_page, invite)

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
    forget_session(response, settings)
    return response


@router.get("/me")
def me(user: CurrentUser) -> Me:
    return Me.model_validate(user, from_attributes=True)


class ChosenLanguage(BaseModel):
    language: Language


@router.put("/me/language")
def choose_language(chosen: ChosenLanguage, user: CurrentUser, db: DbSession) -> Me:
    """The app's, and what Claude writes recipes in for them. Recipes stay as they are."""
    user.language = chosen.language
    db.commit()
    return Me.model_validate(user, from_attributes=True)
