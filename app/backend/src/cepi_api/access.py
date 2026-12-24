"""Who may use CEPI: the one rule for signing in, for sessions and for connected apps."""

import hashlib
from datetime import datetime

from cepi_api.config import Settings
from cepi_api.models import User


def may_enter(email: str, let_in_at: datetime | None, settings: Settings) -> bool:
    """Whoever used an invite link, for good, and whoever is in ALLOWED_EMAILS, while they are.
    Having an account isn't enough."""
    return let_in_at is not None or email.lower() in settings.allowed_email_set


def has_access(user: User, settings: Settings) -> bool:
    return may_enter(user.email, user.let_in_at, settings)


def hash_token(token: str) -> str:
    """What gives access is stored as its SHA-256: a leaked row isn't a cookie or a link."""
    return hashlib.sha256(token.encode()).hexdigest()
