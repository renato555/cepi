"""Public recipes: anyone can read them, signed in or not, and save a copy.

Who runs CEPI publishes some of their own (`sharing.publish`, `Settings.recipe_publishers`) to show
what is possible. Nothing here says whose they are.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from cepi_api import saving
from cepi_api.addresses import code_in
from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.meals import MealName
from cepi_api.models import Recipe, RecipeImage
from cepi_api.recipes import (
    RecipeBasics,
    RecipeDetail,
    RecipeInFull,
    basics,
    detail,
    format_minutes,
    image_version,
    in_full,
    photo_response,
    photo_updated_at,
)
from cepi_api.saving import RecipeNotFound

router = APIRouter(prefix="/api/public")

DbSession = Annotated[Session, Depends(get_session)]

_PUBLIC = Recipe.published_at.is_not(None)

_ADDRESS = Field(description="The last part of its page's address, `/recipes/public/<address>`.")
_MEALS = Field(description="The meals it suits, in the order of a day; empty when nobody said.")


class PublicCard(RecipeBasics):
    address: str = _ADDRESS
    total_time: str = Field(description="Prep and cook time together.")
    meals: list[MealName] = _MEALS


class PublicRecipe(RecipeInFull):
    address: str = _ADDRESS
    meals: list[MealName] = _MEALS


def _photo_url(recipe: Recipe, updated_at: datetime | None) -> str | None:
    if updated_at is None:
        return None
    return f"/api/public/{recipe.address}/image?v={image_version(updated_at)}"


@router.get("")
def list_public(db: DbSession) -> list[PublicCard]:
    """The newest published first."""
    rows = db.execute(
        select(Recipe, RecipeImage.updated_at)
        .outerjoin(RecipeImage, RecipeImage.recipe_id == Recipe.id)
        .where(_PUBLIC)
        .order_by(Recipe.published_at.desc(), Recipe.code)
    )
    return [
        PublicCard(
            address=recipe.address,
            total_time=format_minutes(recipe.prep_minutes + recipe.cook_minutes),
            meals=recipe.meals,
            **basics(recipe, _photo_url(recipe, updated_at)),
        )
        for recipe, updated_at in rows
    ]


def _published(address: str, db: DbSession) -> Recipe:
    """Only the code at the end of the address counts."""
    recipe = db.scalar(select(Recipe).where(Recipe.code == code_in(address), _PUBLIC))
    if recipe is None:
        raise RecipeNotFound
    return recipe


Published = Annotated[Recipe, Depends(_published)]


@router.get("/{address}")
def get_public_recipe(recipe: Published, db: DbSession) -> PublicRecipe:
    return PublicRecipe(
        address=recipe.address,
        meals=recipe.meals,
        **in_full(recipe, _photo_url(recipe, photo_updated_at(db, recipe))),
    )


@router.get("/{address}/image")
def public_image(
    recipe: Published,
    db: DbSession,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    return photo_response(db, Recipe.id == recipe.id, if_none_match)


@router.post("/{address}/copy", status_code=status.HTTP_201_CREATED)
def copy_public_recipe(user: CurrentUser, recipe: Published, db: DbSession) -> RecipeDetail:
    """Saves a copy that is the signed-in user's own."""
    return detail(db, saving.copy_recipe(db, user.id, recipe), user)
