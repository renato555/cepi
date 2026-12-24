"""The routes for invite links: making and cancelling those into CEPI, and what the link's page
needs. `households` makes those into a household; `invite_links` has the rules."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from cepi_api import invite_links
from cepi_api.auth import CurrentUser, MaybeUser
from cepi_api.config import Settings, get_settings
from cepi_api.db import get_session
from cepi_api.models import InviteLink, User
from cepi_api.people import public_name

router = APIRouter(prefix="/api/invite-links")

DbSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]


class OpenLink(BaseModel):
    id: uuid.UUID
    created_at: datetime
    expires_at: datetime


class NewLink(BaseModel):
    link: str = Field(description="CEPI can't show it again.")
    links: list[OpenLink]


def _links(db: Session, user: User) -> list[OpenLink]:
    rows = db.scalars(
        select(InviteLink)
        .where(
            InviteLink.made_by_id == user.id,
            InviteLink.household_id.is_(None),
            invite_links.works(),
        )
        .order_by(InviteLink.created_at.desc(), InviteLink.id)
    )
    return [OpenLink.model_validate(row, from_attributes=True) for row in rows]


@router.get("")
def list_links(user: CurrentUser, db: DbSession) -> list[OpenLink]:
    """The user's unused links into CEPI, the newest first; not those into the household."""
    return _links(db, user)


@router.post("")
def make_link(user: CurrentUser, db: DbSession, settings: AppSettings) -> NewLink:
    link = invite_links.make(db, user, settings)
    db.commit()
    return NewLink(link=link, links=_links(db, user))


@router.delete("/{link_id}")
def cancel_link(link_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[OpenLink]:
    """Fine when it is already gone, e.g. because someone used it: they keep their access."""
    db.execute(
        delete(InviteLink).where(
            InviteLink.id == link_id,
            InviteLink.made_by_id == user.id,
            InviteLink.household_id.is_(None),
        )
    )
    db.commit()
    return _links(db, user)


# --- the link's page ------------------------------------------------------------------------------


class Token(BaseModel):
    token: str = Field(max_length=100)


class LinkInfo(BaseModel):
    household: bool = Field(description="Whether it is also for a household.")
    invited_by: str | None = Field(description="Their name; null when CEPI has none.")
    state: Literal["open", "own", "member", "has_access"] = Field(
        description="open: it is for whoever asks. Otherwise why it isn't: they made it, are in "
        "that household, or can use CEPI already."
    )


class UsedLink(BaseModel):
    page: str = Field(description="Where to answer the household's invitation.")


def _gone() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "This link doesn't work")


def _state(link: InviteLink, user: User | None) -> Literal["open", "own", "member", "has_access"]:
    if user is None:
        return "open"
    if link.made_by_id == user.id:
        return "own"
    if link.household_id is None:
        return "has_access"
    return "member" if link.household_id == user.household_id else "open"


@router.post("/look")
def look(body: Token, user: MaybeUser, db: DbSession, settings: AppSettings) -> LinkInfo:
    """What the link is, for anyone who has it. Doesn't use it."""
    link = invite_links.find(db, body.token, settings)
    if link is None:
        raise _gone()
    return LinkInfo(
        household=link.household_id is not None,
        invited_by=public_name(link.made_by),
        state=_state(link, user),
    )


@router.post("/use")
def use(body: Token, user: CurrentUser, db: DbSession, settings: AppSettings) -> UsedLink:
    """For someone who uses CEPI already: the invitation to the link's household, to accept or
    decline as any other. A link that isn't for them stays unused."""
    link = invite_links.find(db, body.token, settings)
    if link is None or _state(link, user) != "open":
        raise _gone()
    used = invite_links.use(db, body.token, settings)
    if used is None:
        raise _gone()
    invitation_id = invite_links.invite(db, used, user)
    db.commit()
    return UsedLink(page=invite_links.page_after(invitation_id))
