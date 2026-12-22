"""How people are found and named: who lives with whom, and what others get to see of someone."""

import re
import uuid

from sqlalchemy import Select, select
from sqlalchemy.orm import aliased

from cepi_api.models import User

_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_MAX_EMAIL = 320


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


def email_address(text: str) -> str | None:
    """The address as CEPI stores it, in lower case; None when the text isn't one."""
    email = text.strip().lower()
    if len(email) > _MAX_EMAIL or "\x00" in email or not _EMAIL.fullmatch(email):
        return None
    return email
