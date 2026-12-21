"""The signed-in user's recipes: the gallery list, one recipe in full, the photos, and the routes
that write them (`saving` does the work).

Everything is scoped to the signed-in user; another user's recipe or photo answers 404, the same
as a missing one (docs/plans/recipe-gallery.md, Solution → API).
"""

import uuid
from collections.abc import Iterable
from datetime import datetime
from itertools import groupby
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cepi_api import saving
from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.ingredients import IngredientGroup, IngredientLine
from cepi_api.models import Recipe, RecipeImage, RecipeIngredient
from cepi_api.photos import MAX_UPLOAD_BYTES
from cepi_api.saving import RecipeContent, RecipeNotFound

router = APIRouter(prefix="/api")

DbSession = Annotated[Session, Depends(get_session)]


def _recipe_id(recipe_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(recipe_id)
    except ValueError:  # an id nobody has
        raise RecipeNotFound from None


RecipeId = Annotated[uuid.UUID, Depends(_recipe_id)]

# The image URL carries the photo's version, so a new photo gets a new URL and the browser can keep
# the old one for long. The ETag lets it revalidate cheaply anyway.
IMAGE_CACHE_CONTROL = "private, max-age=31536000"


class RecipeSummary(BaseModel):
    """What the gallery card and the full recipe share. `saving.RecipeContent` says how the fields
    are written."""

    id: uuid.UUID
    slug: str
    title: str
    description: str = Field(description="Empty when the recipe has none.")
    servings: int
    prep_minutes: int
    cook_minutes: int
    prep_time: str = Field(description="`prep_minutes` to read.", examples=["1 hr 15 min"])
    cook_time: str = Field(description="`cook_minutes` to read.", examples=["20 min"])
    image_url: str | None = Field(description="URL of the photo; null when the recipe has none.")


class RecipeCard(RecipeSummary):
    """One recipe as the gallery shows it."""

    total_time: str = Field(description="Prep and cook time together.")


class RecipeDetail(RecipeSummary):
    """One recipe in full."""

    ingredients: list[IngredientLine | IngredientGroup]
    instructions: list[str]
    notes: list[str] | None = Field(
        default=None,
        exclude_if=lambda notes: notes is None,
        description="Left out when the recipe has none.",
    )


def format_minutes(minutes: int) -> str:
    """Minutes as the app shows them: 75 → "1 hr 15 min", 60 → "1 hr", 0 → "0 min"."""
    hours, rest = divmod(minutes, 60)
    if hours and rest:
        return f"{hours} hr {rest} min"
    if hours:
        return f"{hours} hr"
    return f"{rest} min"


def group_lines(rows: Iterable[RecipeIngredient]) -> list[IngredientLine | IngredientGroup]:
    """The recipe's lines in order, with neighbours under the same heading as one group."""
    entries: list[IngredientLine | IngredientGroup] = []
    for heading, members in groupby(rows, key=lambda row: row.group_name):
        lines = [IngredientLine.model_validate(row, from_attributes=True) for row in members]
        if heading is None:
            entries.extend(lines)
        else:
            entries.append(IngredientGroup(group=heading, items=lines))
    return entries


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


@router.get("/recipes")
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
            prep_minutes=row.prep_minutes,
            cook_minutes=row.cook_minutes,
            prep_time=format_minutes(row.prep_minutes),
            cook_time=format_minutes(row.cook_minutes),
            total_time=format_minutes(row.prep_minutes + row.cook_minutes),
            image_url=image_url(row.id, row.image_updated_at) if row.image_updated_at else None,
        )
        for row in rows
    ]


def _in_full(db: Session, recipe: Recipe) -> RecipeDetail:
    image_updated_at = db.scalar(
        select(RecipeImage.updated_at).where(RecipeImage.recipe_id == recipe.id)
    )
    return RecipeDetail(
        id=recipe.id,
        slug=recipe.slug,
        title=recipe.title,
        description=recipe.description,
        servings=recipe.servings,
        prep_minutes=recipe.prep_minutes,
        cook_minutes=recipe.cook_minutes,
        prep_time=format_minutes(recipe.prep_minutes),
        cook_time=format_minutes(recipe.cook_minutes),
        ingredients=group_lines(recipe.ingredients),
        instructions=list(recipe.instructions),
        notes=list(recipe.notes) or None,
        image_url=image_url(recipe.id, image_updated_at) if image_updated_at else None,
    )


@router.get("/recipes/{slug}")
def get_recipe(slug: str, user: CurrentUser, db: DbSession) -> RecipeDetail:
    """The signed-in user's recipe with this slug; someone else's is 404, like a missing one."""
    recipe = db.scalar(select(Recipe).where(Recipe.owner_id == user.id, Recipe.slug == slug))
    if recipe is None:
        raise RecipeNotFound
    return _in_full(db, recipe)


@router.get("/recipes/{recipe_id}/image")
def recipe_image(
    recipe_id: RecipeId,
    user: CurrentUser,
    db: DbSession,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """The recipe's photo, only for its owner. 304 when the browser already has this version."""
    owned = (
        select(RecipeImage)
        .join(Recipe, Recipe.id == RecipeImage.recipe_id)
        .where(RecipeImage.recipe_id == recipe_id, Recipe.owner_id == user.id)
    )
    found = db.execute(
        owned.with_only_columns(RecipeImage.updated_at, RecipeImage.content_type)
    ).first()
    if found is None:
        raise RecipeNotFound

    etag = f'"{image_version(found.updated_at)}"'
    headers = {"ETag": etag, "Cache-Control": IMAGE_CACHE_CONTROL}
    if _etag_matches(if_none_match, etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)

    data = db.scalar(owned.with_only_columns(RecipeImage.data))
    if data is None:  # deleted between the two queries
        raise RecipeNotFound
    return Response(content=data, media_type=found.content_type, headers=headers)


@router.get("/ingredient-items")
def list_ingredient_items(user: CurrentUser, db: DbSession) -> list[str]:
    """The distinct item names in the signed-in user's recipes, for the form's suggestions."""
    return list(
        db.scalars(
            select(RecipeIngredient.item)
            .join(Recipe, Recipe.id == RecipeIngredient.recipe_id)
            .where(Recipe.owner_id == user.id)
            .distinct()
            .order_by(RecipeIngredient.item)
        )
    )


# --- writing ------------------------------------------------------------------------------------


@router.post("/recipes", status_code=status.HTTP_201_CREATED)
def create_recipe(content: RecipeContent, user: CurrentUser, db: DbSession) -> RecipeDetail:
    return _in_full(db, saving.create_recipe(db, user.id, content))


@router.put("/recipes/{recipe_id}")
def update_recipe(
    recipe_id: RecipeId, content: RecipeContent, user: CurrentUser, db: DbSession
) -> RecipeDetail:
    """Replaces the whole content; the slug and the photo stay."""
    return _in_full(db, saving.update_recipe(db, user.id, recipe_id, content))


@router.delete("/recipes/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe(recipe_id: RecipeId, user: CurrentUser, db: DbSession) -> None:
    saving.delete_recipe(db, user.id, recipe_id)


async def _uploaded_photo(request: Request, _user: CurrentUser) -> bytes:
    """The request's body, read only for signed-in users and only up to the size limit."""
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_UPLOAD_BYTES:
            break  # `prepare_photo` refuses it by its size
    return bytes(body)


@router.put("/recipes/{recipe_id}/image", status_code=status.HTTP_204_NO_CONTENT)
def set_recipe_image(
    recipe_id: RecipeId,
    user: CurrentUser,
    db: DbSession,
    upload: Annotated[bytes, Depends(_uploaded_photo)],
) -> None:
    """The body is the image file itself: JPEG, PNG or WebP."""
    saving.set_photo(db, user.id, recipe_id, upload)


@router.delete("/recipes/{recipe_id}/image", status_code=status.HTTP_204_NO_CONTENT)
def remove_recipe_image(recipe_id: RecipeId, user: CurrentUser, db: DbSession) -> None:
    saving.remove_photo(db, user.id, recipe_id)
