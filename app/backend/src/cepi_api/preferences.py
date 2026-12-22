"""A person's preferences, which are what Claude remembers about them: what they like and can't eat,
and how they plan and cook. One markdown text, edited in the app or by Claude."""

import uuid
from typing import Annotated, NamedTuple

from fastapi import APIRouter, Depends
from pydantic import BaseModel, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session, undefer

from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.ingredients import Storable
from cepi_api.models import User
from cepi_api.people import household_of, member_name
from cepi_api.saving import OutOfDate

router = APIRouter(prefix="/api")

DbSession = Annotated[Session, Depends(get_session)]

PreferencesText = Annotated[str, StringConstraints(max_length=20_000), Storable]


class SavedPreferences(NamedTuple):
    text: str
    version: int


def read_preferences(db: Session, user_id: uuid.UUID) -> SavedPreferences:
    row = db.execute(
        select(User.preferences, User.preferences_version).where(User.id == user_id)
    ).one()
    return SavedPreferences(*row)


def save_preferences(
    db: Session, user_id: uuid.UUID, text: str, *, version: int | None = None
) -> SavedPreferences:
    """Replace the text. With `version`, only if that is still its version; else `OutOfDate`."""
    # Locked, so that two saves come one after the other.
    user = db.scalars(select(User).where(User.id == user_id).with_for_update()).one()
    if version is not None and version != user.preferences_version:
        raise OutOfDate
    user.preferences = text
    user.preferences_version += 1
    db.commit()
    return SavedPreferences(text, user.preferences_version)


def read_members_preferences(db: Session, user_id: uuid.UUID) -> list[tuple[str, str]]:
    """The name and the text of everyone else in this person's household."""
    others = db.scalars(
        select(User)
        .where(User.id.in_(household_of(user_id)), User.id != user_id)
        .options(undefer(User.preferences))
        .order_by(func.lower(func.coalesce(User.name, User.email)), User.id)
    )
    return [(member_name(other), other.preferences) for other in others]


class Preferences(BaseModel):
    text: PreferencesText


@router.get("/preferences")
def get_preferences(user: CurrentUser, db: DbSession) -> Preferences:
    return Preferences(text=read_preferences(db, user.id).text)


@router.put("/preferences")
def put_preferences(preferences: Preferences, user: CurrentUser, db: DbSession) -> Preferences:
    """Replaces the text; the last save wins."""
    return Preferences(text=save_preferences(db, user.id, preferences.text).text)
