"""The signed-in user's recipes: the gallery list, one recipe in full, and the photos.

Every query is scoped to the signed-in user; another user's recipe or photo answers 404, the same
as a missing one (docs/plans/recipe-gallery.md, Solution → API).
"""

import uuid
from collections.abc import Iterable
from datetime import datetime
from itertools import groupby
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.ingredients import IngredientGroup, IngredientLine
from cepi_api.models import Recipe, RecipeImage, RecipeIngredient

router = APIRouter(prefix="/api/recipes")

DbSession = Annotated[Session, Depends(get_session)]

# The image URL carries the photo's version, so a new photo gets a new URL and the browser can keep
# the old one for long. The ETag lets it revalidate cheaply anyway.
IMAGE_CACHE_CONTROL = "private, max-age=31536000"


class RecipeSummary(BaseModel):
    """What the gallery card and the full recipe share. The descriptions also say how to write a
    recipe."""

    id: uuid.UUID
    slug: str
    title: str = Field(
        description="The full name of the dish, in title case. Be specific: prefer 'Spaghetti "
        "alla Carbonara' over 'Pasta'."
    )
    description: str = Field(
        description="One-line summary of the dish. Capture the essence: key flavour profile, "
        "origin, or what makes it special.",
        examples=["A rich Roman pasta made with eggs, guanciale, and Pecorino — no cream."],
    )
    servings: int = Field(
        description="How many people the amounts feed as written: one whole number, not a range."
    )
    prep_time: str = Field(
        description="Active hands-on time before cooking begins: chopping, marinating, mixing. "
        "Rounded to the nearest 5 minutes; '0 min' if there is no prep.",
        examples=["5 min", "1 hr", "1 hr 15 min"],
    )
    cook_time: str = Field(
        description="Time spent actively cooking or the total oven/stove time. Does not include "
        "passive resting or cooling unless notable. '0 min' for no-cook recipes.",
        examples=["20 min", "1 hr 15 min"],
    )
    image_url: str | None = Field(description="URL of the photo; null when the recipe has none.")


class RecipeCard(RecipeSummary):
    """One recipe as the gallery shows it."""

    total_time: str = Field(description="Prep and cook time together.")


class RecipeDetail(RecipeSummary):
    """One recipe in full."""

    ingredients: list[IngredientLine | IngredientGroup] = Field(
        description="Every ingredient in the order it is used. Recipes with distinct components "
        "group their lines instead of using one flat list."
    )
    instructions: list[str] = Field(
        description="One step per item, without step numbers. Each step describes a single action "
        "or a tightly related set of actions. Include sensory cues (colour, texture, smell) to "
        "help the cook know when something is done. Mention temperatures and timings explicitly. "
        "Assume the reader is a competent home cook but not a professional."
    )
    notes: list[str] | None = Field(
        default=None,
        exclude_if=lambda notes: notes is None,
        description="Left out when there is nothing to add. Anything that helps the cook succeed "
        "or adapt the recipe: substitutions for hard-to-find ingredients, make-ahead or storage "
        "instructions, common mistakes and how to avoid them, scaling advice if it does not scale "
        "linearly, suggested pairings or serving ideas.",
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
    return RecipeDetail(
        id=recipe.id,
        slug=recipe.slug,
        title=recipe.title,
        description=recipe.description,
        servings=recipe.servings,
        prep_time=format_minutes(recipe.prep_minutes),
        cook_time=format_minutes(recipe.cook_minutes),
        ingredients=group_lines(recipe.ingredients),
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
