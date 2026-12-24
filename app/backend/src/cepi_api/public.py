"""Public recipes: everyone who uses CEPI can read them and save a copy. Visitors can't.

They are CEPI's own, to show what is possible, and who runs CEPI writes them with `collection`. Each
dish has a version in every language; people get the one in the language of their app, whichever
version's address they come with.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status
from pydantic import Field
from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.orm import Session, aliased

from cepi_api import saving
from cepi_api.addresses import code_in
from cepi_api.auth import CurrentUser, current_user
from cepi_api.db import get_session
from cepi_api.language import Language
from cepi_api.meals import MealName
from cepi_api.models import PublicDish, Recipe, RecipeImage
from cepi_api.recipes import (
    RecipeBasics,
    RecipeDetail,
    RecipeInFull,
    basics,
    detail,
    image_version,
    in_full,
    photo_response,
    photo_updated_at,
)
from cepi_api.saving import RecipeNotFound

router = APIRouter(prefix="/api/public", dependencies=[Depends(current_user)])

DbSession = Annotated[Session, Depends(get_session)]

_ADDRESS = Field(description="The last part of its page's address, `/recipes/public/<address>`.")
_MEALS = Field(description="The meals it suits, in the order of a day; empty when nobody said.")


class PublicCard(RecipeBasics):
    address: str = _ADDRESS
    meals: list[MealName] = _MEALS


class PublicRecipe(RecipeInFull):
    address: str = _ADDRESS
    meals: list[MealName] = _MEALS


def is_public(language: Language) -> ColumnElement[bool]:
    """The public recipes that someone whose app is in this language gets."""
    return and_(Recipe.dish_key.is_not(None), Recipe.language == language)


def mixed() -> tuple[ColumnElement, ...]:
    """The order of public recipes, for a query that joins `PublicDish`: the newest first. Many come
    at once: those are mixed, always in the same way, so that the first ones aren't all of a kind.
    """
    return PublicDish.published_at.desc(), func.md5(PublicDish.key)


def _photo_url(recipe: Recipe, updated_at: datetime | None) -> str | None:
    if updated_at is None:
        return None
    return f"/api/public/{recipe.address}/image?v={image_version(updated_at)}"


@router.get("")
def list_public(user: CurrentUser, db: DbSession) -> list[PublicCard]:
    rows = db.execute(
        select(Recipe, RecipeImage.updated_at)
        .join(PublicDish, PublicDish.key == Recipe.dish_key)
        .outerjoin(RecipeImage, RecipeImage.recipe_id == Recipe.id)
        .where(is_public(user.language))
        .order_by(*mixed())
    )
    return [
        PublicCard(
            address=recipe.address,
            meals=recipe.meals,
            **basics(recipe, _photo_url(recipe, updated_at)),
        )
        for recipe, updated_at in rows
    ]


def _published(address: str, user: CurrentUser, db: DbSession) -> Recipe:
    """The dish at this address, in the reader's language. Only the code at the end counts."""
    asked_for = aliased(Recipe)
    recipe = db.scalar(
        select(Recipe)
        # Never true for people's recipes, which have no key.
        .join(asked_for, asked_for.dish_key == Recipe.dish_key)
        .where(asked_for.code == code_in(address), is_public(user.language))
    )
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
