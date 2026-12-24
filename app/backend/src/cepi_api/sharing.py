"""Sharing a recipe by a link or as a public recipe, and saving a copy.

A shared recipe stays its owner's; the reader sees it live, read-only, and can save a copy that is
theirs. See docs/plans/recipe-sharing.md. `recipes.can_read` is the rule for the household; here a
valid token is the only other way in. `public` has the public recipes.
"""

import logging
import re
import secrets
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cepi_api import saving
from cepi_api.auth import CurrentUser
from cepi_api.config import Settings, get_settings
from cepi_api.db import get_session
from cepi_api.models import Recipe, RecipeLink, User
from cepi_api.people import public_name
from cepi_api.recipes import (
    RecipeDetail,
    RecipeId,
    RecipeInFull,
    can_read,
    detail,
    image_version,
    in_full,
    photo_response,
    photo_updated_at,
)
from cepi_api.saving import RecipeNotFound

router = APIRouter(prefix="/api")

DbSession = Annotated[Session, Depends(get_session)]
AppSettings = Annotated[Settings, Depends(get_settings)]


# --- the owner's side -----------------------------------------------------------------------------


class Sharing(BaseModel):
    """Whether people outside the owner's household can read a recipe."""

    link: str | None = Field(description="The public link; null while it is off.")
    public: bool | None = Field(
        description="Whether it is a public recipe; null for who can't publish."
    )


def _sharing(db: Session, recipe_id: uuid.UUID, user: User, settings: Settings) -> Sharing:
    token = db.scalar(select(RecipeLink.token).where(RecipeLink.recipe_id == recipe_id))
    published = db.scalar(select(Recipe.published_at).where(Recipe.id == recipe_id)) is not None
    return Sharing(
        link=f"{settings.public_origin}/shared/{token}" if token else None,
        # Someone who may no longer put recipes there can still take theirs off.
        public=published if published or settings.may_publish(user.email) else None,
    )


@router.get("/recipes/{recipe_id}/sharing")
def get_sharing(
    recipe_id: RecipeId, user: CurrentUser, db: DbSession, settings: AppSettings
) -> Sharing:
    owned = select(Recipe.id).where(Recipe.id == recipe_id, Recipe.owner_id == user.id)
    if db.scalar(owned) is None:
        raise RecipeNotFound
    return _sharing(db, recipe_id, user, settings)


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
    return _sharing(db, recipe_id, user, settings)


@router.delete("/recipes/{recipe_id}/sharing/link")
def turn_link_off(
    recipe_id: RecipeId, user: CurrentUser, db: DbSession, settings: AppSettings
) -> Sharing:
    """The link stops working for good; turning it on again makes another one."""
    saving.lock_recipe(db, user.id, recipe_id)
    db.execute(delete(RecipeLink).where(RecipeLink.recipe_id == recipe_id))
    db.commit()
    return _sharing(db, recipe_id, user, settings)


@router.put("/recipes/{recipe_id}/sharing/public")
def publish(
    recipe_id: RecipeId, user: CurrentUser, db: DbSession, settings: AppSettings
) -> Sharing:
    """Everyone who uses CEPI finds and reads it from now on, as it is at any time, without its
    owner's name."""
    recipe = saving.lock_recipe(db, user.id, recipe_id)
    if not settings.may_publish(user.email):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You can't publish recipes")
    if recipe.published_at is None:
        recipe.published_at = func.now()
    db.commit()
    return _sharing(db, recipe_id, user, settings)


@router.delete("/recipes/{recipe_id}/sharing/public")
def unpublish(
    recipe_id: RecipeId, user: CurrentUser, db: DbSession, settings: AppSettings
) -> Sharing:
    """Copies that people saved stay theirs."""
    saving.lock_recipe(db, user.id, recipe_id).published_at = None
    db.commit()
    return _sharing(db, recipe_id, user, settings)


# --- copies ---------------------------------------------------------------------------------------


@router.post("/recipes/{recipe_id}/copy", status_code=status.HTTP_201_CREATED)
def copy_members_recipe(recipe_id: RecipeId, user: CurrentUser, db: DbSession) -> RecipeDetail:
    """Saves a copy of a recipe of the household that is the user's own."""
    source = db.scalar(select(Recipe).where(Recipe.id == recipe_id, can_read(user.id)))
    if source is None:
        raise RecipeNotFound
    return detail(db, saving.copy_recipe(db, user.id, source), user)


# --- the public link ------------------------------------------------------------------------------


class SharedRecipe(RecipeInFull):
    """What anyone with the link gets: the recipe and its owner's name, and nothing that leads to
    anything else of theirs."""

    owner_name: str | None = Field(description="Whose recipe it is; null when CEPI has no name.")


def _not_listed(response: Response) -> None:
    response.headers["X-Robots-Tag"] = "noindex"


shared = APIRouter(prefix="/shared/{token}", dependencies=[Depends(_not_listed)])


def _has_link(token: str):
    return Recipe.id.in_(select(RecipeLink.recipe_id).where(RecipeLink.token == token))


def _linked_recipe(token: str, db: DbSession) -> Recipe:
    # PostgreSQL has no text with a null character.
    recipe = None if "\x00" in token else db.scalar(select(Recipe).where(_has_link(token)))
    if recipe is None:
        raise RecipeNotFound
    return recipe


LinkedRecipe = Annotated[Recipe, Depends(_linked_recipe)]


@shared.get("")
def get_shared_recipe(token: str, recipe: LinkedRecipe, db: DbSession) -> SharedRecipe:
    """The recipe behind a public link, for anyone. A link that is off is like one that never
    was."""
    updated_at = photo_updated_at(db, recipe)
    photo = f"/api/shared/{token}/image?v={image_version(updated_at)}" if updated_at else None
    return SharedRecipe(
        owner_name=public_name(db.get_one(User, recipe.owner_id)), **in_full(recipe, photo)
    )


@shared.get("/image")
def shared_recipe_image(
    recipe: LinkedRecipe,
    db: DbSession,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    response = photo_response(db, Recipe.id == recipe.id, if_none_match)
    _not_listed(response)
    return response


@shared.post("/copy", status_code=status.HTTP_201_CREATED)
def copy_shared_recipe(user: CurrentUser, recipe: LinkedRecipe, db: DbSession) -> RecipeDetail:
    """Saves a copy that is the signed-in user's own."""
    return detail(db, saving.copy_recipe(db, user.id, recipe), user)


router.include_router(shared)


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
