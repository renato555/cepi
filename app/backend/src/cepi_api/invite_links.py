"""Invite links: each lets one person into CEPI, and one for a household also invites them to it.

Anyone who uses CEPI makes as many as they like. A link works until someone uses it, for
LINK_LIFETIME, and while whoever made it has access; one for a household only while they are in it.
Looking at it doesn't use it: only a completed sign-in does (`auth`), or a signed-in person who asks
for the household's invitation (`invites`). A used link is deleted, so nobody can tell a used one
from one that never was.

The token is in the link's fragment, which browsers don't send: it is in no access log, Referer or
preview. The page sends it on in the body of requests. Only its hash is stored.
"""

import re
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cepi_api.access import has_access, hash_token
from cepi_api.config import Settings
from cepi_api.models import HouseholdInvitation, InviteLink, User
from cepi_api.people import lock_households

LINK_LIFETIME = timedelta(days=7)
PAGE = "/invite"


def _now() -> datetime:
    return datetime.now(UTC)


def page_of(token: str) -> str:
    """The link's page. Nothing that isn't like a token gets into an address."""
    return f"{PAGE}#{token}" if re.fullmatch(r"[A-Za-z0-9_-]{1,100}", token) else PAGE


def works():
    """Whether an `InviteLink` isn't too old."""
    return InviteLink.expires_at > _now()


def make(db: Session, user: User, settings: Settings, household_id: uuid.UUID | None = None) -> str:
    """A new link, as it can be shown this once (not committed)."""
    db.execute(delete(InviteLink).where(~works()))
    token = secrets.token_urlsafe(32)
    db.add(
        InviteLink(
            token_hash=hash_token(token),
            made_by_id=user.id,
            household_id=household_id,
            expires_at=_now() + LINK_LIFETIME,
        )
    )
    return settings.public_origin + page_of(token)


def find(db: Session, token: str, settings: Settings) -> InviteLink | None:
    """The link, if it works; nothing says why it doesn't."""
    link = db.scalar(select(InviteLink).where(InviteLink.token_hash == hash_token(token), works()))
    return link if link is not None and has_access(link.made_by, settings) else None


@dataclass(frozen=True)
class Used:
    """What a link was for."""

    made_by_id: uuid.UUID
    household_id: uuid.UUID | None


def use(db: Session, token: str, settings: Settings) -> Used | None:
    """Takes the link, which works for nobody else once this is committed. None if it doesn't
    work."""
    # So that whoever made it doesn't leave the household before the invitation is there.
    lock_households(db)
    link = find(db, token, settings)
    if link is None:
        return None
    used = Used(link.made_by_id, link.household_id)
    # Of two at the same moment, the second waits here and then finds nothing.
    taken = db.scalar(
        delete(InviteLink).where(InviteLink.id == link.id).returning(InviteLink.id),
        execution_options={"synchronize_session": False},
    )
    db.expunge(link)
    return used if taken else None


def invite(db: Session, used: Used, user: User) -> uuid.UUID | None:
    """Leaves the household's invitation for the user, who still has to accept it. None when there
    is nothing to accept."""
    if used.household_id is None or used.household_id == user.household_id:
        return None
    key = {"household_id": used.household_id, "email": user.email.lower()}
    db.execute(
        insert(HouseholdInvitation)
        .values(id=uuid.uuid4(), invited_by_id=used.made_by_id, **key)
        .on_conflict_do_nothing()
    )
    return db.scalar(select(HouseholdInvitation.id).filter_by(**key))


def page_after(invitation_id: uuid.UUID | None) -> str:
    """Where whoever used a link goes on: to the household's question, or to the start."""
    return f"/groceries?invitation={invitation_id}" if invitation_id else "/"
