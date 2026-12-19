"""The signed-in user's recipes: the gallery list, one recipe in full, and the photos.

Every query is scoped to the signed-in user; another user's recipe or photo answers 404, the same
as a missing one (docs/plans/recipe-gallery.md, Solution → API).
"""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.models import Recipe, RecipeImage
from cepi_api.recipe_import import format_minutes

router = APIRouter(prefix="/api/recipes")

DbSession = Annotated[Session, Depends(get_session)]

# The image URL carries the photo's version, so a new photo gets a new URL and the browser can keep
# the old one for long. The ETag lets it revalidate cheaply anyway.
IMAGE_CACHE_CONTROL = "private, max-age=31536000"


class RecipeCard(BaseModel):
    """One recipe as the gallery shows it. Times are in the schema's format ("1 hr 15 min")."""

    id: uuid.UUID
    slug: str
    title: str
    description: str
    servings: str
    prep_time: str
    cook_time: str
    total_time: str
    image_url: str | None


class IngredientGroup(BaseModel):
    """A named group of ingredient lines, e.g. "For the sauce"."""

    group: str
    items: list[str]


class RecipeDetail(BaseModel):
    """One recipe in full: the shape of `recipes/recipe.schema.json` plus id, slug and image URL.

    `notes` is left out when the recipe has none, as in the schema. `image_url` is null without a
    photo.
    """

    id: uuid.UUID
    slug: str
    title: str
    description: str
    servings: str
    prep_time: str
    cook_time: str
    ingredients: list[str | IngredientGroup]
    instructions: list[str]
    notes: list[str] | None = Field(default=None, exclude_if=lambda notes: notes is None)
    image_url: str | None


def image_version(updated_at: datetime) -> str:
    """The photo's version: its `updated_at`, which changes only when the bytes change."""
    return str(int(updated_at.timestamp() * 1_000_000))


def image_url(recipe_id: uuid.UUID, updated_at: datetime) -> str:
    return f"/api/recipes/{recipe_id}/image?v={image_version(updated_at)}"


def _etag_matches(if_none_match: str | None, etag: str) -> bool:
    """RFC 9110 weak comparison of an `If-None-Match` header against our (strong) ETag."""
    if not if_none_match:
        return False
    for candidate in if_none_match.split(","):
        candidate = candidate.strip()
        if candidate == "*" or candidate.removeprefix("W/") == etag:
            return True
    return False


@router.get("")
def list_recipes(user: CurrentUser, db: DbSession) -> list[RecipeCard]:
    """The signed-in user's recipes as gallery cards, by title. Never loads photo bytes."""
    rows = db.execute(
        select(
            Recipe.id,
            Recipe.slug,
            Recipe.title,
            Recipe.description,
            Recipe.servings,
            Recipe.prep_minutes,
            Recipe.cook_minutes,
            RecipeImage.updated_at.label("image_updated_at"),
        )
        .outerjoin(RecipeImage, RecipeImage.recipe_id == Recipe.id)
        .where(Recipe.owner_id == user.id)
        .order_by(func.lower(Recipe.title), Recipe.slug)
    )
    return [
        RecipeCard(
            id=row.id,
            slug=row.slug,
            title=row.title,
            description=row.description,
            servings=row.servings,
            prep_time=format_minutes(row.prep_minutes),
            cook_time=format_minutes(row.cook_minutes),
            total_time=format_minutes(row.prep_minutes + row.cook_minutes),
            image_url=image_url(row.id, row.image_updated_at) if row.image_updated_at else None,
        )
        for row in rows
    ]


@router.get("/{slug}")
def get_recipe(slug: str, user: CurrentUser, db: DbSession) -> RecipeDetail:
    """The signed-in user's recipe with this slug; someone else's is 404, like a missing one."""
    row = db.execute(
        select(Recipe, RecipeImage.updated_at.label("image_updated_at"))
        .outerjoin(RecipeImage, RecipeImage.recipe_id == Recipe.id)
        .where(Recipe.owner_id == user.id, Recipe.slug == slug)
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    recipe: Recipe = row.Recipe
    ingredients: list[Any] = recipe.ingredients
    return RecipeDetail(
        id=recipe.id,
        slug=recipe.slug,
        title=recipe.title,
        description=recipe.description,
        servings=recipe.servings,
        prep_time=format_minutes(recipe.prep_minutes),
        cook_time=format_minutes(recipe.cook_minutes),
        ingredients=ingredients,
        instructions=list(recipe.instructions),
        notes=list(recipe.notes) or None,
        image_url=image_url(recipe.id, row.image_updated_at) if row.image_updated_at else None,
    )


@router.get("/{recipe_id}/image")
def recipe_image(
    recipe_id: str,
    user: CurrentUser,
    db: DbSession,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """The recipe's photo, only for its owner. 304 when the browser already has this version."""
    not_found = HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    try:
        rid = uuid.UUID(recipe_id)
    except ValueError:
        raise not_found from None

    owned = (
        select(RecipeImage)
        .join(Recipe, Recipe.id == RecipeImage.recipe_id)
        .where(RecipeImage.recipe_id == rid, Recipe.owner_id == user.id)
    )
    found = db.execute(
        owned.with_only_columns(RecipeImage.updated_at, RecipeImage.content_type)
    ).first()
    if found is None:
        raise not_found

    etag = f'"{image_version(found.updated_at)}"'
    headers = {"ETag": etag, "Cache-Control": IMAGE_CACHE_CONTROL}
    if _etag_matches(if_none_match, etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)

    data = db.scalar(owned.with_only_columns(RecipeImage.data))
    if data is None:  # deleted between the two queries
        raise not_found
    return Response(content=data, media_type=found.content_type, headers=headers)
