"""Households: who is in the user's, inviting someone by a link, and leaving.

Members read each other's recipes (`recipes.can_read`) and, through the MCP, preferences.
Both follow from `users.household_id` alone, so access begins and ends with it. So does access to
what the household owns, its groceries and what is usual (`groceries`): whoever joins uses
the household's; their own groceries are gone, and what was usual for them is usual for all.
Whoever leaves starts with empty ones. See
docs/plans/households.md and docs/plans/simplify.md.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload

from cepi_api import invite_links
from cepi_api.auth import CurrentUser
from cepi_api.config import Settings, get_settings
from cepi_api.db import get_session
from cepi_api.models import (
    Household,
    HouseholdInvitation,
    InviteLink,
    ItemSection,
    User,
    UsualItem,
)
from cepi_api.people import HOUSEHOLDS_LOCK, lock_households, member_name, public_name
from cepi_api.refusals import Refusal

router = APIRouter(prefix="/api")

DbSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]


class HouseholdError(Refusal):
    """This change to the household isn't possible."""


def _lock(db: Session, user: User) -> None:
    """Changes to households come one after the other, all of them: each concerns two households,
    and they are rare. Afterwards `user.household_id` is what it is now."""
    lock_households(db)
    db.refresh(user, ["household_id"])


def hold_household(db: Session, user_id: uuid.UUID) -> uuid.UUID:
    """The household this person is in, for changing something that belongs to it: nobody joins or
    leaves one until the transaction ends. Such changes don't wait for each other."""
    db.execute(select(func.pg_advisory_xact_lock_shared(HOUSEHOLDS_LOCK)))
    return db.scalars(select(User.household_id).where(User.id == user_id)).one()


def hold_household_alone(db: Session, user_id: uuid.UUID) -> uuid.UUID:
    """The same, and other such changes to this household wait until the transaction ends."""
    household_id = hold_household(db, user_id)
    db.execute(
        select(Household.id).where(Household.id == household_id).with_for_update(key_share=True)
    )
    return household_id


def _members(db: Session, household_id: uuid.UUID) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(User.household_id == household_id)
            .order_by(func.lower(func.coalesce(User.name, User.email)), User.id)
        )
    )


# --- the user's household -------------------------------------------------------------------------


class Member(BaseModel):
    id: uuid.UUID
    name: str = Field(description="Their email address when CEPI has no name.")
    me: bool
    picture_url: str | None = Field(description="Their Google picture, if there is one.")


class OpenInvitation(BaseModel):
    id: uuid.UUID
    email: str
    invited_by: str


class OpenLink(BaseModel):
    """An invite link that nobody has used yet."""

    id: uuid.UUID
    made_by: str
    created_at: datetime
    expires_at: datetime


class HouseholdInfo(BaseModel):
    """The user's household. Someone alone is its only member."""

    members: list[Member] = Field(description="The user comes first.")
    invitations: list[OpenInvitation] = Field(description="Not answered yet.")
    links: list[OpenLink] = Field(description="The unused links into it, the newest first.")


class NewHouseholdLink(BaseModel):
    link: str = Field(description="CEPI can't show it again.")
    household: HouseholdInfo


def _household(db: Session, user: User) -> HouseholdInfo:
    members = [
        Member(
            id=member.id,
            name=member_name(member),
            me=member.id == user.id,
            picture_url=member.picture_url,
        )
        for member in _members(db, user.household_id)
    ]
    invitations = db.scalars(
        select(HouseholdInvitation)
        .where(HouseholdInvitation.household_id == user.household_id)
        .options(joinedload(HouseholdInvitation.invited_by))
        .order_by(HouseholdInvitation.email)
    )
    links = db.scalars(
        select(InviteLink)
        .where(InviteLink.household_id == user.household_id, invite_links.works())
        .options(joinedload(InviteLink.made_by))
        .order_by(InviteLink.created_at.desc(), InviteLink.id)
    )
    return HouseholdInfo(
        members=sorted(members, key=lambda member: not member.me),
        invitations=[
            OpenInvitation(id=each.id, email=each.email, invited_by=member_name(each.invited_by))
            for each in invitations
        ],
        links=[
            OpenLink(
                id=each.id,
                made_by=member_name(each.made_by),
                created_at=each.created_at,
                expires_at=each.expires_at,
            )
            for each in links
        ],
    )


@router.get("/household")
def get_household(user: CurrentUser, db: DbSession) -> HouseholdInfo:
    return _household(db, user)


@router.post("/household/links")
def make_link(user: CurrentUser, db: DbSession, settings: AppSettings) -> NewHouseholdLink:
    """A link that lets one person into CEPI and invites them to the household (`invite_links`)."""
    _lock(db, user)
    link = invite_links.make(db, user, settings, user.household_id)
    db.commit()
    return NewHouseholdLink(link=link, household=_household(db, user))


@router.delete("/household/links/{link_id}")
def cancel_link(link_id: uuid.UUID, user: CurrentUser, db: DbSession) -> HouseholdInfo:
    """Any member can. Fine when it is already gone, e.g. because someone used it."""
    _lock(db, user)
    db.execute(
        delete(InviteLink).where(
            InviteLink.id == link_id, InviteLink.household_id == user.household_id
        )
    )
    db.commit()
    return _household(db, user)


@router.delete("/household/invitations/{invitation_id}")
def withdraw(invitation_id: uuid.UUID, user: CurrentUser, db: DbSession) -> HouseholdInfo:
    """Any member can. Fine when it is already gone, e.g. because it was answered."""
    _lock(db, user)
    db.execute(
        delete(HouseholdInvitation).where(
            HouseholdInvitation.id == invitation_id,
            HouseholdInvitation.household_id == user.household_id,
        )
    )
    db.commit()
    return _household(db, user)


@router.delete("/household/members/{member_id}")
def remove_member(member_id: uuid.UUID, user: CurrentUser, db: DbSession) -> HouseholdInfo:
    """Takes a member out of the user's household, or the user themself, who leaves that way. They
    go on in a household of their own, with no groceries. Fine when they are
    already gone."""
    _lock(db, user)
    members = _members(db, user.household_id)
    leaving = next((member for member in members if member.id == member_id), None)
    if leaving is not None and len(members) > 1:
        # Whoever is out can't bring others in any more.
        db.execute(
            delete(HouseholdInvitation).where(HouseholdInvitation.invited_by_id == leaving.id)
        )
        db.execute(
            delete(InviteLink).where(
                InviteLink.made_by_id == leaving.id, InviteLink.household_id.is_not(None)
            )
        )
        leaving.household = Household()
    db.commit()
    return _household(db, user)


def leave_for_good(db: Session, user: User) -> None:
    """Deletes the person, for `account`, and everything that hangs on them (not committed). Their
    household goes with them when nobody else is in it."""
    _lock(db, user)
    household_id = user.household_id
    alone = len(_members(db, household_id)) == 1
    # Not `db.delete`, which would first load what the database deletes by itself.
    db.execute(delete(User).where(User.id == user.id))
    if alone:
        db.execute(delete(Household).where(Household.id == household_id))


# --- invitations for the user ---------------------------------------------------------------------


class ReceivedInvitation(BaseModel):
    id: uuid.UUID
    invited_by: str = Field(description="Their email address when CEPI has no name.")
    others: list[str | None] = Field(
        description="The names of the household's other members; null for one without a name."
    )


def _received(user: User):
    return select(HouseholdInvitation).where(
        HouseholdInvitation.email == user.email.lower(),
        HouseholdInvitation.household_id != user.household_id,
    )


def _find_received(db: Session, user: User, invitation_id: uuid.UUID) -> HouseholdInvitation:
    invitation = db.scalar(_received(user).where(HouseholdInvitation.id == invitation_id))
    if invitation is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such invitation")
    return invitation


@router.get("/invitations")
def list_received_invitations(user: CurrentUser, db: DbSession) -> list[ReceivedInvitation]:
    """The invitations for the signed-in user's email address, the oldest first."""
    invitations = db.scalars(
        _received(user)
        .options(joinedload(HouseholdInvitation.invited_by))
        .order_by(HouseholdInvitation.created_at, HouseholdInvitation.id)
    )
    return [
        ReceivedInvitation(
            id=each.id,
            invited_by=member_name(each.invited_by),
            others=[
                public_name(member)
                for member in _members(db, each.household_id)
                if member.id != each.invited_by_id
            ],
        )
        for each in invitations
    ]


@router.post("/invitations/{invitation_id}/accept")
def accept(invitation_id: uuid.UUID, user: CurrentUser, db: DbSession) -> HouseholdInfo:
    """Moves the user into the household. Theirs, where they were alone, is gone then, with its
    groceries and the invitations they had sent. What was usual there is added to what is usual in
    the household, and so are the shop sections chosen there, where the household has chosen none.
    What is the person's own stays: recipes and preferences."""
    _lock(db, user)
    invitation = _find_received(db, user, invitation_id)
    left = user.household_id
    if len(_members(db, left)) > 1:
        raise HouseholdError(
            "in_household_with_others",
            "You are in a household with others. Leave it first, on the Groceries page, "
            "to accept this.",
        )
    theirs = select(literal(invitation.household_id), UsualItem.name).where(
        UsualItem.household_id == left
    )
    db.execute(
        insert(UsualItem).from_select(["household_id", "name"], theirs).on_conflict_do_nothing()
    )
    sections = select(
        literal(invitation.household_id), ItemSection.name, ItemSection.section
    ).where(ItemSection.household_id == left)
    db.execute(
        insert(ItemSection)
        .from_select(["household_id", "name", "section"], sections)
        .on_conflict_do_nothing()
    )
    user.household_id = invitation.household_id
    db.delete(invitation)
    db.flush()
    db.execute(delete(Household).where(Household.id == left))
    db.commit()
    return _household(db, user)


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def decline(invitation_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    """Fine when it is already gone."""
    _lock(db, user)
    db.execute(
        delete(HouseholdInvitation).where(
            HouseholdInvitation.id == invitation_id,
            HouseholdInvitation.email == user.email.lower(),
        )
    )
    db.commit()
