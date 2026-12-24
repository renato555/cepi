"""How people are found and named: who lives with whom, and what others get to see of someone."""

import uuid

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, aliased

from cepi_api.models import User

# Any number, as long as nothing else locks it.
HOUSEHOLDS_LOCK = 4_201_001


def lock_households(db: Session) -> None:
    """Changes to households come one after the other, all of them, until the transaction ends."""
    db.execute(select(func.pg_advisory_xact_lock(HOUSEHOLDS_LOCK)))


def household_of(user_id: uuid.UUID) -> Select[tuple[uuid.UUID]]:
    """The ids of everyone in this person's household as it is now, their own included."""
    person = aliased(User)
    return (
        select(User.id)
        .join(person, person.household_id == User.household_id)
        .where(person.id == user_id)
    )


def public_name(user: User) -> str | None:
    """The user's name for others to see. Never their email address, also not as a name."""
    return user.name if user.name and "@" not in user.name else None


def member_name(user: User) -> str:
    """The user's name for the people in their household and those they invite: the email address
    when there is no name."""
    return public_name(user) or user.email
