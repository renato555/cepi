"""What someone can ask of CEPI about their data: whom to write to, and deleting their account.
The privacy page (`Privacy.tsx`) says what CEPI keeps; it has to change with the models."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from cepi_api import households
from cepi_api.auth import CurrentUser, forget_session
from cepi_api.config import Settings, get_settings
from cepi_api.db import get_session
from cepi_api.models import HouseholdInvitation

router = APIRouter(prefix="/api")

DbSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]


class Contact(BaseModel):
    email: str | None = Field(description="Of who runs this CEPI; null when they didn't say.")


@router.get("/contact")
def contact(settings: AppSettings) -> Contact:
    """For everyone, visitors too."""
    return Contact(email=settings.contact_email or None)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(user: CurrentUser, db: DbSession, settings: AppSettings) -> Response:
    """Deletes the person and all that is theirs: recipes with photos and links, preferences,
    sessions, connected apps, and invitations from and to them. The groceries go too, unless
    someone else is in the household. Copies that others saved are theirs and stay."""
    households.leave_for_good(db, user)
    db.execute(
        delete(HouseholdInvitation).where(HouseholdInvitation.email == func.lower(user.email))
    )
    db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    forget_session(response, settings)
    return response
