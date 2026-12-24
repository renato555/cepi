"""CEPI as a small OAuth authorization server for apps that use its MCP, such as Claude.

Flow (see docs/plans/cepi-mcp.md, Solution → Sign-in): the app registers itself and opens
`/authorize`, which sends the browser to the web app's `/connect` page with the request, signed.
There the person, signed in as usual, allows it (`connected_apps`), and the app exchanges the
one-time code for an access and a refresh token. The MCP SDK's handlers check what the protocol says
(PKCE, matching addresses, expiry); this module stores things and applies CEPI's own rules.
"""

import functools
import logging
import secrets
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Concatenate

from anyio import to_thread
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import (
    InvalidRedirectUriError,
    OAuthClientInformationFull,
    OAuthToken,
)
from pydantic import AnyUrl, BaseModel, ValidationError
from sqlalchemy import ColumnElement, delete, exists, select, update
from sqlalchemy.orm import Session

from cepi_api import models
from cepi_api.access import has_access
from cepi_api.auth import hash_token, sign, unsign
from cepi_api.config import Settings
from cepi_api.db import new_session
from cepi_api.models import AppConnection, OAuthClient, OAuthCode, User

log = logging.getLogger(__name__)

# The only scope: full use of the MCP's tools.
SCOPE = "cepi"

REQUEST_MAX_AGE = 30 * 60  # seconds to sign in with Google and press Allow
CODE_LIFETIME = timedelta(minutes=5)
ACCESS_LIFETIME = timedelta(hours=1)
# Without use: every refresh starts it again.
REFRESH_LIFETIME = timedelta(days=90)
# Claude Code sessions share a connection and may renew it at the same moment, so a refresh token
# that was just replaced still works.
REUSE_GRACE = timedelta(minutes=1)
CLIENT_LIFETIME = timedelta(days=90)  # for clients nobody is connected with
LAST_USED_EVERY = timedelta(minutes=1)

LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "[::1]")
MAX_RETURN_ADDRESSES = 20
MAX_RETURN_ADDRESS = 500
MAX_NAME = 80
# The signed request travels in a URL, and in a cookie during the Google sign-in.
MAX_REQUEST = 2000


def _now() -> datetime:
    return datetime.now(UTC)


def mcp_url(settings: Settings) -> str:
    return settings.public_origin + "/mcp"


# --- return addresses -----------------------------------------------------------------------------


def is_local(address: AnyUrl) -> bool:
    """An app on the person's own computer, waiting on a port it picked."""
    return address.scheme == "http" and address.host in LOOPBACK_HOSTS


def _may_register(address: AnyUrl) -> bool:
    # Only web addresses: the browser goes there from CEPI's page, where `javascript:` would run.
    return (
        (is_local(address) or (address.scheme == "https" and bool(address.host)))
        and address.username is None
        and address.password is None
        and address.fragment is None
        and len(str(address)) <= MAX_RETURN_ADDRESS
    )


def _same_address(asked: AnyUrl, registered: AnyUrl) -> bool:
    """The same address; for one on the person's computer, on any port."""
    # Parsed the same way: the SDK's models differ in whether an empty path becomes "/".
    asked, registered = AnyUrl(str(asked)), AnyUrl(str(registered))
    if is_local(asked) and is_local(registered):
        if asked.username or asked.password or asked.fragment is not None:
            return False
        return (asked.host, asked.path, asked.query) == (
            registered.host,
            registered.path,
            registered.query,
        )
    return asked == registered


class RegisteredClient(OAuthClientInformationFull):
    def validate_redirect_uri(self, redirect_uri: AnyUrl | None) -> AnyUrl:
        if redirect_uri is None:
            return super().validate_redirect_uri(None)
        if any(_same_address(redirect_uri, known) for known in self.redirect_uris or []):
            return redirect_uri
        raise InvalidRedirectUriError("This app did not register that redirect_uri")


# --- the request the person is asked about --------------------------------------------------------


class ConnectRequest(BaseModel):
    """What `/authorize` was asked for, already checked."""

    client_id: str
    redirect_uri: str
    redirect_uri_given: bool
    code_challenge: str
    state: str | None


def _sign_request(request: ConnectRequest, settings: Settings) -> str:
    payload = {"connect": request.model_dump(), "iat": int(time.time())}
    return sign(payload, settings.session_secret)


def read_request(signed: str, settings: Settings) -> ConnectRequest | None:
    """The request from the `/connect` page's address; None if it is too old or not ours."""
    if not settings.session_secret:
        return None
    payload = unsign(signed, settings.session_secret, REQUEST_MAX_AGE)
    try:
        return ConnectRequest.model_validate((payload or {}).get("connect"))
    except ValidationError:
        return None


def allow(db: Session, user_id: uuid.UUID, request: ConnectRequest) -> str:
    """The person allowed it: the address that takes a one-time code back to the app."""
    code = secrets.token_urlsafe(32)
    db.execute(delete(OAuthCode).where(OAuthCode.expires_at < _now()))
    db.add(
        OAuthCode(
            id=hash_token(code),
            client_id=request.client_id,
            user_id=user_id,
            redirect_uri=request.redirect_uri,
            redirect_uri_given=request.redirect_uri_given,
            code_challenge=request.code_challenge,
            expires_at=_now() + CODE_LIFETIME,
        )
    )
    db.commit()
    return construct_redirect_uri(request.redirect_uri, code=code, state=request.state)


def refuse(request: ConnectRequest) -> str:
    """The person said no: the address that tells the app so."""
    return construct_redirect_uri(request.redirect_uri, error="access_denied", state=request.state)


# --- connections ----------------------------------------------------------------------------------


def is_connected() -> ColumnElement[bool]:
    """Whether an `AppConnection` can still be used: it has a refresh token that works."""
    return exists().where(
        models.OAuthToken.connection_id == AppConnection.id,
        models.OAuthToken.kind == "refresh",
        models.OAuthToken.replaced_at.is_(None),
        models.OAuthToken.expires_at > _now(),
    )


def _remove_unused(db: Session) -> None:
    db.execute(delete(AppConnection).where(~is_connected()))
    db.execute(
        delete(OAuthClient).where(
            OAuthClient.last_used_at < _now() - CLIENT_LIFETIME,
            ~exists().where(AppConnection.client_id == OAuthClient.id),
        )
    )


def _issue_tokens(db: Session, connection_id: uuid.UUID) -> OAuthToken:
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    for kind, token, lifetime in (
        ("access", access, ACCESS_LIFETIME),
        ("refresh", refresh, REFRESH_LIFETIME),
    ):
        db.add(
            models.OAuthToken(
                id=hash_token(token),
                connection_id=connection_id,
                kind=kind,
                expires_at=_now() + lifetime,
            )
        )
    return OAuthToken(
        access_token=access,
        refresh_token=refresh,
        expires_in=int(ACCESS_LIFETIME.total_seconds()),
        scope=SCOPE,
    )


# --- what the SDK's handlers call -----------------------------------------------------------------


def _with_db[**P, R](
    method: Callable[Concatenate[Any, Session, P], R],
) -> Callable[Concatenate[Any, P], Awaitable[R]]:
    """The SDK awaits these methods; the database is used from a worker thread."""

    @functools.wraps(method)
    async def run(self: Any, *args: P.args, **kwargs: P.kwargs) -> R:
        def work() -> R:
            with new_session() as db:
                return method(self, db, *args, **kwargs)

        return await to_thread.run_sync(work)

    return run


class OAuthProvider:
    """The SDK's `OAuthAuthorizationServerProvider`, on CEPI's database."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _is_invited(self, user: User) -> bool:
        return has_access(user, self.settings)

    @_with_db
    def get_client(self, db: Session, client_id: str) -> RegisteredClient | None:
        client = db.get(OAuthClient, client_id)
        if client is None:
            return None
        return RegisteredClient.model_validate(
            {
                "client_id": client.id,
                "client_name": client.name,
                "redirect_uris": client.redirect_uris,
                "token_endpoint_auth_method": "none",
                "scope": SCOPE,
            }
        )

    @_with_db
    def register_client(self, db: Session, client: OAuthClientInformationFull) -> None:
        addresses = [AnyUrl(str(address)) for address in client.redirect_uris or []]
        if not addresses or len(addresses) > MAX_RETURN_ADDRESSES:
            raise RegistrationError(
                "invalid_redirect_uri", f"Register 1 to {MAX_RETURN_ADDRESSES} redirect_uris"
            )
        if not all(_may_register(address) for address in addresses):
            raise RegistrationError(
                "invalid_redirect_uri",
                "redirect_uris must be https, or http on localhost, without a fragment",
            )
        # Shown to the person, so nothing that could rearrange the text around it.
        name = "".join(c for c in client.client_name or "" if c.isprintable()).strip()

        # What the app is told it got. Every client is public: a secret handed to whoever asks
        # proves nothing, PKCE is what protects the code.
        client.client_name = name[:MAX_NAME] or "An app without a name"
        client.token_endpoint_auth_method = "none"
        client.client_secret = None
        client.client_secret_expires_at = None
        client.grant_types = ["authorization_code", "refresh_token"]
        client.scope = SCOPE

        _remove_unused(db)
        db.add(
            OAuthClient(
                id=client.client_id,
                name=client.client_name,
                redirect_uris=[str(address) for address in addresses],
            )
        )
        db.commit()

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        """To the page that asks the person."""
        if not self.settings.session_secret:
            raise AuthorizeError("temporarily_unavailable", "Sign-in isn't set up here")
        if params.resource and params.resource.rstrip("/") != mcp_url(self.settings):
            raise AuthorizeError("invalid_target", f"The resource is {mcp_url(self.settings)}")
        signed = _sign_request(
            ConnectRequest(
                client_id=client.client_id,
                redirect_uri=str(params.redirect_uri),
                redirect_uri_given=params.redirect_uri_provided_explicitly,
                code_challenge=params.code_challenge,
                state=params.state,
            ),
            self.settings,
        )
        if len(signed) > MAX_REQUEST:
            raise AuthorizeError("invalid_request", "The request is too long")
        return f"{self.settings.public_origin}/connect?request={signed}"

    @_with_db
    def load_authorization_code(
        self, db: Session, client: OAuthClientInformationFull, code: str
    ) -> AuthorizationCode | None:
        row = db.get(OAuthCode, hash_token(code))
        if row is None or row.client_id != client.client_id:
            return None
        return AuthorizationCode(
            code=code,
            scopes=[SCOPE],
            expires_at=row.expires_at.timestamp(),
            client_id=row.client_id,
            code_challenge=row.code_challenge,
            redirect_uri=AnyUrl(row.redirect_uri),
            redirect_uri_provided_explicitly=row.redirect_uri_given,
            subject=str(row.user_id),
        )

    @_with_db
    def exchange_authorization_code(
        self, db: Session, client: OAuthClientInformationFull, code: AuthorizationCode
    ) -> OAuthToken:
        # Taken out in one statement, so it works once even for two requests at the same moment.
        user_id = db.scalar(
            delete(OAuthCode)
            .where(OAuthCode.id == hash_token(code.code))
            .returning(OAuthCode.user_id)
        )
        user = db.get(User, user_id) if user_id else None
        if user is None or not self._is_invited(user):
            db.commit()
            raise TokenError("invalid_grant", "authorization code does not exist")

        # Connecting the same app again replaces its connection.
        db.execute(
            delete(AppConnection).where(
                AppConnection.user_id == user.id, AppConnection.client_id == client.client_id
            )
        )
        connection = AppConnection(user_id=user.id, client_id=client.client_id)
        db.add(connection)
        db.flush()
        tokens = _issue_tokens(db, connection.id)
        db.execute(
            update(OAuthClient)
            .where(OAuthClient.id == client.client_id)
            .values(last_used_at=_now())
        )
        db.commit()
        return tokens

    @_with_db
    def load_refresh_token(
        self, db: Session, client: OAuthClientInformationFull, token: str
    ) -> RefreshToken | None:
        """Also one that was replaced: `exchange_refresh_token` decides what that means."""
        row = db.get(models.OAuthToken, hash_token(token))
        connection = row.connection if row is not None and row.kind == "refresh" else None
        if row is None or connection is None or connection.client_id != client.client_id:
            return None
        return RefreshToken(
            token=token,
            client_id=connection.client_id,
            scopes=[SCOPE],
            expires_at=int(row.expires_at.timestamp()),
            subject=str(connection.user_id),
        )

    @_with_db
    def exchange_refresh_token(
        self,
        db: Session,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        invalid = TokenError("invalid_grant", "refresh token does not exist")
        token_id = hash_token(refresh_token.token)
        # The connection is locked first, so that two refreshes come one after the other.
        connection = db.scalar(
            select(AppConnection)
            .where(
                AppConnection.id
                == select(models.OAuthToken.connection_id)
                .where(models.OAuthToken.id == token_id)
                .scalar_subquery()
            )
            .with_for_update()
        )
        token = db.get(models.OAuthToken, token_id)
        if connection is None or token is None or not self._is_invited(connection.user):
            raise invalid

        now = _now()
        if token.replaced_at is None:
            token.replaced_at = now
        elif now - token.replaced_at > REUSE_GRACE:
            # Someone has a copy, and there is no telling who is who.
            log.warning("Ended connection %s: a replaced refresh token came back", connection.id)
            db.delete(connection)
            db.commit()
            raise invalid
        db.execute(
            delete(models.OAuthToken).where(
                models.OAuthToken.connection_id == connection.id,
                models.OAuthToken.expires_at < now,
            )
        )
        tokens = _issue_tokens(db, connection.id)
        db.commit()
        return tokens

    @_with_db
    def load_access_token(self, db: Session, token: str) -> AccessToken | None:
        """Runs on every call to the MCP, so whatever ends access does so at once."""
        row = db.get(models.OAuthToken, hash_token(token))
        now = _now()
        if row is None or row.kind != "access" or row.expires_at <= now:
            return None
        connection = row.connection
        if connection is None or not self._is_invited(connection.user):
            return None
        found = AccessToken(
            token=token,
            client_id=connection.client_id,
            scopes=[SCOPE],
            expires_at=int(row.expires_at.timestamp()),
            resource=mcp_url(self.settings),
            subject=str(connection.user_id),
        )
        if now - connection.last_used_at > LAST_USED_EVERY:
            db.execute(
                update(AppConnection)
                .where(AppConnection.id == connection.id)
                .values(last_used_at=now)
            )
            db.commit()
        return found

    @_with_db
    def revoke_token(self, db: Session, token: AccessToken | RefreshToken) -> None:
        """The app signs itself out: the whole connection ends."""
        connection_id = (
            select(models.OAuthToken.connection_id)
            .where(models.OAuthToken.id == hash_token(token.token))
            .scalar_subquery()
        )
        db.execute(delete(AppConnection).where(AppConnection.id == connection_id))
        db.commit()
