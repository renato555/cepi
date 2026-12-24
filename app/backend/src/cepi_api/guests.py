"""Who let whom into CEPI, for whoever runs it: `python -m cepi_api.guests`. Not shown in the app.

Everyone is below the person whose invite link they used (`User.invited_by_id`)."""

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from cepi_api.access import has_access
from cepi_api.config import Settings, get_settings
from cepi_api.db import new_session
from cepi_api.models import User


def _line(user: User, settings: Settings) -> str:
    who = f"{user.name} <{user.email}>" if user.name else user.email
    if user.let_in_at is None:
        how = "in ALLOWED_EMAILS" if has_access(user, settings) else "no access any more"
    else:
        how = f"let in on {user.let_in_at:%Y-%m-%d}"
        if user.invited_by_id is None:
            how += ", by whom isn't known (before this was kept, or their account is deleted)"
    return f"{who}, {how}"


def tree(db: Session, settings: Settings) -> list[str]:
    """Everyone, each with those they let in below them, the oldest accounts first."""
    people = list(db.scalars(select(User).order_by(User.created_at, User.id)))
    let_in = defaultdict(list)
    for user in people:
        let_in[user.invited_by_id].append(user)
    lines: list[str] = []
    seen = set()

    # Two people can have let each other in, when one lost access in between: so everyone gets a
    # turn at the top, and nobody comes twice.
    for start in [*let_in[None], *people]:
        below = [(start, 0)]
        while below:
            user, depth = below.pop()
            if user.id in seen:
                continue
            seen.add(user.id)
            lines.append("    " * depth + _line(user, settings))
            below.extend((guest, depth + 1) for guest in reversed(let_in[user.id]))
    return lines


def main() -> None:
    with new_session() as db:
        print("\n".join(tree(db, get_settings())) or "Nobody yet")


if __name__ == "__main__":
    main()
