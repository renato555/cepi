"""Recipes for the signed-in user: the household's list, one recipe in full, the photos, and the
routes that write them (`saving` does the work).

A recipe or photo the user may not read answers 404, the same as a missing one. `can_read` is the
rule for reading; writing is for the owner alone. `sharing` has the rest about other people's
recipes.
"""

import uuid
from collections.abc import Iterable
from datetime import datetime
from itertools import groupby
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.orm import Session

from cepi_api import generation, saving
from cepi_api.addresses import code_in
from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.generation import PhotoGenerationInfo, Wish
from cepi_api.ingredients import IngredientGroup, IngredientLine
from cepi_api.models import Recipe, RecipeImage, RecipeIngredient, RecipeShare, User
from cepi_api.nutrition import Nutrition, values_of
from cepi_api.people import household_of, member_name, public_name
from cepi_api.photos import MAX_UPLOAD_BYTES
from cepi_api.saving import RecipeChange, RecipeContent, RecipeNotFound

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


class RecipeNutrition(Nutrition):
    outdated: bool = Field(
        description="The ingredients or servings changed since; the values may no longer match."
    )


class RecipeBasics(BaseModel):
    """What every answer about a recipe has. `saving.RecipeContent` says how the fields are
    written."""

    title: str
    description: str = Field(description="Empty when the recipe has none.")
    servings: int
    prep_minutes: int
    cook_minutes: int
    prep_time: str = Field(description="`prep_minutes` to read.", examples=["1 hr 15 min"])
    cook_time: str = Field(description="`cook_minutes` to read.", examples=["20 min"])
    image_url: str | None = Field(description="URL of the photo; null when the recipe has none.")
    nutrition: RecipeNutrition | None = Field(
        description="An estimate of what one serving contains; null when the recipe has none."
    )


class RecipeInFull(RecipeBasics):
    ingredients: list[IngredientLine | IngredientGroup]
    instructions: list[str]
    notes: list[str] | None = Field(
        default=None,
        exclude_if=lambda notes: notes is None,
        description="Left out when the recipe has none.",
    )


class RecipeCard(RecipeBasics):
    """One recipe as the gallery shows it."""

    id: uuid.UUID
    address: str = Field(description="The last part of its page's address, `/recipes/<address>`.")
    total_time: str = Field(description="Prep and cook time together.")
    mine: bool = Field(description="Whether it is the user's own.")
    owner_name: str | None = Field(description="Whose recipe it is; null when CEPI has no name.")


class RecipeDetail(RecipeInFull):
    """One recipe in full, for its owner, their household or someone it is shared with."""

    id: uuid.UUID
    address: str = Field(description="The last part of its page's address, `/recipes/<address>`.")
    mine: bool = Field(description="Whether it is the user's own; only then they can change it.")
    in_household: bool = Field(
        description="Whether it is in the household's list: the user's own, or another member's."
    )
    owner_name: str | None = Field(description="Whose recipe it is; null when CEPI has no name.")
    photo_generation: PhotoGenerationInfo | None = Field(
        description="Null for anyone but the owner, or when this CEPI can't generate any. A recipe "
        "that has a photo can get one only after that is removed."
    )


def can_read(user: User) -> ColumnElement[bool]:
    """The recipes this user may read: those of everyone in their household, their own included, and
    those shared with their email address."""
    return or_(is_in_household(user.id), is_shared_with(user))


def is_in_household(user_id: uuid.UUID) -> ColumnElement[bool]:
    """The recipes of everyone who is in this person's household now, their own included."""
    return Recipe.owner_id.in_(household_of(user_id))


def is_shared_with(user: User) -> ColumnElement[bool]:
    return Recipe.id.in_(
        select(RecipeShare.recipe_id).where(RecipeShare.email == user.email.lower())
    )


def _owner_name(owner: User, user: User) -> str | None:
    """What this user gets to see of a recipe's owner."""
    return member_name(owner) if owner.household_id == user.household_id else public_name(owner)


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


def list_cards(db: Session, which: ColumnElement[bool], user: User) -> list[RecipeCard]:
    """Recipes as this user's cards, by title. Never loads photo bytes. The caller sees to it that
    `which` has only recipes they may read."""
    rows = db.execute(
        select(Recipe, RecipeImage.updated_at, User)
        .join(User, User.id == Recipe.owner_id)
        .outerjoin(RecipeImage, RecipeImage.recipe_id == Recipe.id)
        .where(which)
        .order_by(func.lower(Recipe.title), Recipe.code)
    )
    return [
        RecipeCard(
            id=recipe.id,
            address=recipe.address,
            total_time=format_minutes(recipe.prep_minutes + recipe.cook_minutes),
            mine=owner.id == user.id,
            owner_name=_owner_name(owner, user),
            **basics(recipe, image_url(recipe.id, updated_at) if updated_at else None),
        )
        for recipe, updated_at, owner in rows
    ]


def nutrition_of(recipe: Recipe) -> Nutrition | None:
    return None if recipe.calories is None else Nutrition.model_validate(values_of(recipe))


def basics(recipe: Recipe, photo_url: str | None) -> dict[str, Any]:
    """The fields of `RecipeBasics`."""
    nutrition = nutrition_of(recipe)
    return {
        "title": recipe.title,
        "description": recipe.description,
        "servings": recipe.servings,
        "prep_minutes": recipe.prep_minutes,
        "cook_minutes": recipe.cook_minutes,
        "prep_time": format_minutes(recipe.prep_minutes),
        "cook_time": format_minutes(recipe.cook_minutes),
        "image_url": photo_url,
        "nutrition": nutrition
        and RecipeNutrition(**nutrition.model_dump(), outdated=recipe.nutrition_outdated),
    }


def in_full(recipe: Recipe, photo_url: str | None) -> dict[str, Any]:
    """The fields of `RecipeInFull`."""
    return {
        **basics(recipe, photo_url),
        "ingredients": group_lines(recipe.ingredients),
        "instructions": list(recipe.instructions),
        "notes": list(recipe.notes) or None,
    }


def photo_updated_at(db: Session, recipe: Recipe) -> datetime | None:
    return db.scalar(select(RecipeImage.updated_at).where(RecipeImage.recipe_id == recipe.id))


def detail(db: Session, recipe: Recipe, user: User) -> RecipeDetail:
    """The recipe as this user gets it. The caller checks that they may read it."""
    updated_at = photo_updated_at(db, recipe)
    owner = db.get_one(User, recipe.owner_id)
    return RecipeDetail(
        id=recipe.id,
        address=recipe.address,
        mine=owner.id == user.id,
        in_household=owner.household_id == user.household_id,
        owner_name=_owner_name(owner, user),
        **in_full(recipe, image_url(recipe.id, updated_at) if updated_at else None),
        photo_generation=(
            generation.describe(db, user.id, recipe.id) if owner.id == user.id else None
        ),
    )


def photo_response(db: Session, which: ColumnElement[bool], if_none_match: str | None) -> Response:
    """The photo of the one recipe that `which` describes, access included. 304 when the browser
    already has this version."""
    photo = select(RecipeImage).join(Recipe, Recipe.id == RecipeImage.recipe_id).where(which)
    found = db.execute(
        photo.with_only_columns(RecipeImage.updated_at, RecipeImage.content_type)
    ).first()
    if found is None:
        raise RecipeNotFound

    etag = f'"{image_version(found.updated_at)}"'
    headers = {"ETag": etag, "Cache-Control": IMAGE_CACHE_CONTROL}
    if _etag_matches(if_none_match, etag):
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)

    data = db.scalar(photo.with_only_columns(RecipeImage.data))
    if data is None:  # deleted between the two queries
        raise RecipeNotFound
    return Response(content=data, media_type=found.content_type, headers=headers)


@router.get("/recipes")
def list_recipes(user: CurrentUser, db: DbSession) -> list[RecipeCard]:
    """The recipes of everyone in the signed-in user's household as gallery cards, by title."""
    return list_cards(db, is_in_household(user.id), user)


@router.get("/recipes/{address}")
def get_recipe(address: str, user: CurrentUser, db: DbSession) -> RecipeDetail:
    """The recipe at this address, if the user may read it. Only the code at the end counts."""
    recipe = db.scalar(select(Recipe).where(Recipe.code == code_in(address), can_read(user)))
    if recipe is None:
        raise RecipeNotFound
    return detail(db, recipe, user)


@router.get("/recipes/{recipe_id}/image")
def recipe_image(
    recipe_id: RecipeId,
    user: CurrentUser,
    db: DbSession,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """The recipe's photo, for whoever may read the recipe."""
    return photo_response(db, and_(Recipe.id == recipe_id, can_read(user)), if_none_match)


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
    return detail(db, saving.create_recipe(db, user.id, content), user)


@router.put("/recipes/{recipe_id}")
def update_recipe(
    recipe_id: RecipeId, change: RecipeChange, user: CurrentUser, db: DbSession
) -> RecipeDetail:
    """Replaces the whole content; the code and the photo stay, and the nutrition if it isn't
    mentioned."""
    return detail(db, saving.update_recipe(db, user.id, recipe_id, change), user)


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


class PhotoWish(BaseModel):
    wish: Annotated[Wish, generation.WISH] = ""


@router.post("/recipes/{recipe_id}/image/generate", status_code=status.HTTP_202_ACCEPTED)
def generate_recipe_image(
    recipe_id: RecipeId, body: PhotoWish, user: CurrentUser, db: DbSession
) -> RecipeDetail:
    """Starts making a photo and answers at once; the recipe says when it is there."""
    return detail(db, generation.start(db, user.id, recipe_id, body.wish), user)
