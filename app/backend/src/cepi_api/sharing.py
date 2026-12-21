"""Sharing a recipe: with a person, by email address, and with anyone, by a public link.

A shared recipe stays its owner's; the reader sees it live, read-only, and can save a copy that is
theirs. See docs/plans/recipe-sharing.md. `recipes.can_read` is the rule for signed-in readers;
here a valid token is the only other way in.
"""

import logging
import re
import secrets
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cepi_api import saving
from cepi_api.auth import CurrentUser
from cepi_api.config import Settings, get_settings
from cepi_api.db import get_session
from cepi_api.models import Recipe, RecipeLink, RecipeShare, User
from cepi_api.recipes import (
    RecipeCard,
    RecipeDetail,
    RecipeId,
    RecipeInFull,
    can_read,
    detail,
    image_version,
    in_full,
    is_shared_with,
    list_cards,
    photo_response,
    photo_updated_at,
    public_name,
)
from cepi_api.saving import RecipeNotFound

router = APIRouter(prefix="/api")

DbSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]

EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
MAX_EMAIL = 320


class ShareError(ValueError):
    """The recipe can't be shared like this; the message says why, for the user."""


# --- the owner's side -----------------------------------------------------------------------------


class SharedPerson(BaseModel):
    id: uuid.UUID
    email: str


class Sharing(BaseModel):
    """Who can read a recipe besides its owner."""

    people: list[SharedPerson]
    link: str | None = Field(description="The public link; null while it is off.")


class NewPerson(BaseModel):
    email: str


def _sharing(db: Session, recipe_id: uuid.UUID, settings: Settings) -> Sharing:
    people = db.scalars(
        select(RecipeShare).where(RecipeShare.recipe_id == recipe_id).order_by(RecipeShare.email)
    )
    token = db.scalar(select(RecipeLink.token).where(RecipeLink.recipe_id == recipe_id))
    return Sharing(
        people=[SharedPerson(id=person.id, email=person.email) for person in people],
        link=f"{settings.public_origin}/shared/{token}" if token else None,
    )


@router.get("/recipes/{recipe_id}/sharing")
def get_sharing(
    recipe_id: RecipeId, user: CurrentUser, db: DbSession, settings: AppSettings
) -> Sharing:
    owned = select(Recipe.id).where(Recipe.id == recipe_id, Recipe.owner_id == user.id)
    if db.scalar(owned) is None:
        raise RecipeNotFound
    return _sharing(db, recipe_id, settings)


@router.post("/recipes/{recipe_id}/sharing/people")
def share_with_person(
    recipe_id: RecipeId,
    person: NewPerson,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
) -> Sharing:
    """Shares the recipe with an email address; fine when it already is. The answer is the same
    whether or not the address has an account."""
    saving.lock_recipe(db, user.id, recipe_id)
    email = person.email.strip().lower()
    if len(email) > MAX_EMAIL or "\x00" in email or not EMAIL.fullmatch(email):
        raise ShareError("This isn't an email address.")
    if email == user.email.lower():
        raise ShareError("This is your own address; the recipe is already yours.")
    db.execute(
        insert(RecipeShare)
        .values(id=uuid.uuid4(), recipe_id=recipe_id, email=email)
        .on_conflict_do_nothing()
    )
    db.commit()
    return _sharing(db, recipe_id, settings)


@router.delete("/recipes/{recipe_id}/sharing/people/{share_id}")
def stop_sharing_with_person(
    recipe_id: RecipeId,
    share_id: uuid.UUID,
    user: CurrentUser,
    db: DbSession,
    settings: AppSettings,
) -> Sharing:
    """Fine when it is already gone, e.g. because the reader removed it."""
    saving.lock_recipe(db, user.id, recipe_id)
    db.execute(
        delete(RecipeShare).where(RecipeShare.id == share_id, RecipeShare.recipe_id == recipe_id)
    )
    db.commit()
    return _sharing(db, recipe_id, settings)


@router.post("/recipes/{recipe_id}/sharing/link")
def turn_link_on(
    recipe_id: RecipeId, user: CurrentUser, db: DbSession, settings: AppSettings
) -> Sharing:
    """Makes a new link, or keeps the one that is on."""
    saving.lock_recipe(db, user.id, recipe_id)
    db.execute(
        insert(RecipeLink)
        .values(recipe_id=recipe_id, token=secrets.token_urlsafe(32))
        .on_conflict_do_nothing()
    )
    db.commit()
    return _sharing(db, recipe_id, settings)


@router.delete("/recipes/{recipe_id}/sharing/link")
def turn_link_off(
    recipe_id: RecipeId, user: CurrentUser, db: DbSession, settings: AppSettings
) -> Sharing:
    """The link stops working for good; turning it on again makes another one."""
    saving.lock_recipe(db, user.id, recipe_id)
    db.execute(delete(RecipeLink).where(RecipeLink.recipe_id == recipe_id))
    db.commit()
    return _sharing(db, recipe_id, settings)


# --- a person it is shared with -------------------------------------------------------------------


class SharedCard(RecipeCard):
    """Someone else's recipe as "Shared with you" shows it."""

    owner_name: str | None = Field(description="Whose recipe it is; null when CEPI has no name.")


@router.get("/shared-with-me")
def list_shared_with_me(user: CurrentUser, db: DbSession) -> list[SharedCard]:
    """Other people's recipes that are shared with the signed-in user, by title."""
    others = and_(is_shared_with(user), Recipe.owner_id != user.id)
    return [
        SharedCard(**card.model_dump(), owner_name=public_name(owner))
        for card, owner in list_cards(db, others)
    ]


@router.delete("/shared-with-me/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_my_list(recipe_id: RecipeId, user: CurrentUser, db: DbSession) -> None:
    """The user doesn't want the recipe any more. Fine when it is already gone."""
    db.execute(
        delete(RecipeShare).where(
            RecipeShare.recipe_id == recipe_id, RecipeShare.email == user.email.lower()
        )
    )
    db.commit()


@router.post("/recipes/{recipe_id}/copy", status_code=status.HTTP_201_CREATED)
def copy_shared_recipe(recipe_id: RecipeId, user: CurrentUser, db: DbSession) -> RecipeDetail:
    """Saves a copy that is the user's own."""
    source = db.scalar(select(Recipe).where(Recipe.id == recipe_id, can_read(user)))
    if source is None:
        raise RecipeNotFound
    return detail(db, saving.copy_recipe(db, user.id, source), user)


# --- the public link ------------------------------------------------------------------------------


class PublicRecipe(RecipeInFull):
    """What anyone with the link gets: the recipe and its owner's name, and nothing that leads to
    anything else of theirs."""

    owner_name: str | None = Field(description="Whose recipe it is; null when CEPI has no name.")


def _not_listed(response: Response) -> None:
    response.headers["X-Robots-Tag"] = "noindex"


public = APIRouter(prefix="/shared/{token}", dependencies=[Depends(_not_listed)])


def _has_link(token: str):
    return Recipe.id.in_(select(RecipeLink.recipe_id).where(RecipeLink.token == token))


def _linked_recipe(token: str, db: DbSession) -> Recipe:
    # PostgreSQL has no text with a null character.
    recipe = None if "\x00" in token else db.scalar(select(Recipe).where(_has_link(token)))
    if recipe is None:
        raise RecipeNotFound
    return recipe


LinkedRecipe = Annotated[Recipe, Depends(_linked_recipe)]


@public.get("")
def get_public_recipe(token: str, recipe: LinkedRecipe, db: DbSession) -> PublicRecipe:
    """The recipe behind a public link, for anyone. A link that is off is like one that never
    was."""
    updated_at = photo_updated_at(db, recipe)
    photo = f"/api/shared/{token}/image?v={image_version(updated_at)}" if updated_at else None
    return PublicRecipe(
        owner_name=public_name(db.get_one(User, recipe.owner_id)), **in_full(recipe, photo)
    )


@public.get("/image")
def public_recipe_image(
    recipe: LinkedRecipe,
    db: DbSession,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    response = photo_response(db, Recipe.id == recipe.id, if_none_match)
    _not_listed(response)
    return response


@public.post("/copy", status_code=status.HTTP_201_CREATED)
def copy_public_recipe(user: CurrentUser, recipe: LinkedRecipe, db: DbSession) -> RecipeDetail:
    """Saves a copy that is the signed-in user's own."""
    return detail(db, saving.copy_recipe(db, user.id, recipe), user)


router.include_router(public)


# A link's token in a request's path, also inside `?next=` on the way to signing in.
_TOKEN_IN_PATH = re.compile(r"(/|%2F)(shared)(/|%2F)[^/?&%\s]+", re.IGNORECASE)


class _HideTokens(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                _TOKEN_IN_PATH.sub(r"\1\2\3[token]", arg) if isinstance(arg, str) else arg
                for arg in record.args
            )
        return True


def keep_tokens_out_of_logs() -> None:
    """Uvicorn writes every request's path to its access log; a link's token must not be there."""
    log = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, _HideTokens) for f in log.filters):
        log.addFilter(_HideTokens())
