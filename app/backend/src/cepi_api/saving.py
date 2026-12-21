"""Writing recipes: the check a recipe must pass, and the functions that save, change and delete.

The API's routes and the MCP's tools call these. Each one takes the owner, touches only their
recipes, and commits. See docs/plans/recipe-editor.md, Solution → API and save logic.
"""

import re
import unicodedata
import uuid
from typing import Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cepi_api.ingredients import (
    MAX_LINES,
    WRITE_CONFIG,
    NewIngredientEntry,
    NewIngredientGroup,
    Storable,
)
from cepi_api.models import Recipe, RecipeImage, RecipeIngredient
from cepi_api.photos import STORED_TYPE, prepare_photo

MAX_SERVINGS = 100
MAX_MINUTES = 7 * 24 * 60
# The whole recipe as JSON. Claude Code takes at most 25,000 tokens from a tool.
MAX_CHARACTERS = 50_000

Title = Annotated[str, StringConstraints(min_length=1, max_length=200), Storable]
Description = Annotated[str, StringConstraints(max_length=1000), Storable]
Paragraph = Annotated[str, StringConstraints(min_length=1, max_length=4000), Storable]
Minutes = Annotated[int, Field(strict=True, ge=0, le=MAX_MINUTES)]


class RecipeNotFound(LookupError):
    """The owner has no such recipe. Someone else's is no different from a missing one."""


class OutOfDate(Exception):
    """It was saved since the version that the change is based on. Nothing was written."""


class RecipeContent(BaseModel):
    """Everything a recipe says, as it is written. The descriptions say how to write one."""

    model_config = WRITE_CONFIG

    title: Title = Field(
        description="The full name of the dish, in title case. Be specific: prefer 'Spaghetti "
        "alla Carbonara' over 'Pasta'.",
    )
    description: Description = Field(
        default="",
        description="One-line summary of the dish. Capture the essence: key flavour profile, "
        "origin, or what makes it special. Empty when there is nothing to say.",
        examples=["A rich Roman pasta made with eggs, guanciale, and Pecorino — no cream."],
    )
    servings: int = Field(
        strict=True,
        ge=1,
        le=MAX_SERVINGS,
        description="How many people the amounts feed as written: one whole number, not a range.",
    )
    prep_minutes: Minutes = Field(
        description="Active hands-on time before cooking begins, in minutes: chopping, "
        "marinating, mixing. Rounded to the nearest 5 minutes; 0 if there is no prep.",
        examples=[5, 75],
    )
    cook_minutes: Minutes = Field(
        description="Time spent actively cooking or the total oven/stove time, in minutes. Does "
        "not include passive resting or cooling unless notable. 0 for no-cook recipes.",
        examples=[20, 75],
    )
    ingredients: list[NewIngredientEntry] = Field(
        min_length=1,
        max_length=MAX_LINES,
        description="Every ingredient in the order it is used. Recipes with distinct components "
        "group their lines instead of using one flat list.",
    )
    instructions: list[Paragraph] = Field(
        min_length=1,
        max_length=100,
        description="One step per item, without step numbers. Each step describes a single action "
        "or a tightly related set of actions. Include sensory cues (colour, texture, smell) to "
        "help the cook know when something is done. Mention temperatures and timings explicitly. "
        "Assume the reader is a competent home cook but not a professional.",
    )
    notes: list[Paragraph] = Field(
        default=[],
        max_length=100,
        description="Left out when there is nothing to add. Anything that helps the cook succeed "
        "or adapt the recipe: substitutions for hard-to-find ingredients, make-ahead or storage "
        "instructions, common mistakes and how to avoid them, scaling advice if it does not scale "
        "linearly, suggested pairings or serving ideas.",
    )

    @model_validator(mode="after")
    def _check_size(self) -> Self:
        if len(ingredient_rows(self)) > MAX_LINES:
            raise PydanticCustomError(
                "too_many_lines",
                "A recipe can have at most {max_lines} ingredient lines",
                {"max_lines": MAX_LINES},
            )
        if len(self.model_dump_json()) > MAX_CHARACTERS:
            raise PydanticCustomError(
                "recipe_too_long",
                "The recipe is too long: at most {max_characters} characters altogether",
                {"max_characters": MAX_CHARACTERS},
            )
        return self


def ingredient_rows(content: RecipeContent) -> list[RecipeIngredient]:
    """The recipe's lines as table rows, in order; groups become each line's heading."""
    rows = []
    for entry in content.ingredients:
        grouped = isinstance(entry, NewIngredientGroup)
        for line in entry.items if grouped else [entry]:
            rows.append(
                RecipeIngredient(group_name=entry.group if grouped else None, **line.model_dump())
            )
    return rows


# --- slugs --------------------------------------------------------------------------------------

MAX_SLUG = 100
# Letters that don't come apart into a plain letter and an accent.
PLAIN_LETTERS = str.maketrans({"đ": "d", "ß": "ss", "ł": "l", "ø": "o", "æ": "ae", "œ": "oe"})


def slugify(title: str) -> str:
    """'Čobanac & Đuveč' → 'cobanac-duvec'."""
    plain = unicodedata.normalize("NFKD", title.lower().translate(PLAIN_LETTERS))
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    plain = re.sub(r"['’]", "", plain)
    slug = re.sub(r"[^a-z0-9]+", "-", plain).strip("-")
    if len(slug) > MAX_SLUG:
        slug = slug[: MAX_SLUG + 1].rpartition("-")[0] or slug[:MAX_SLUG]
    return slug or "recipe"


def _free_slug(db: Session, owner_id: uuid.UUID, title: str) -> str:
    base = slugify(title)
    taken = set(
        db.scalars(
            select(Recipe.slug).where(
                Recipe.owner_id == owner_id, Recipe.slug.startswith(base, autoescape=True)
            )
        )
    )
    slug, n = base, 1
    while slug in taken:
        n += 1
        slug = f"{base}-{n}"
    return slug


# --- save, change, delete -----------------------------------------------------------------------


def _lock_recipe(db: Session, owner_id: uuid.UUID, recipe_id: uuid.UUID) -> Recipe:
    """The owner's recipe, locked so that two writes to it come one after the other."""
    recipe = db.scalar(
        select(Recipe).where(Recipe.id == recipe_id, Recipe.owner_id == owner_id).with_for_update()
    )
    if recipe is None:
        raise RecipeNotFound
    return recipe


def _fill(recipe: Recipe, content: RecipeContent) -> None:
    recipe.title = content.title
    recipe.description = content.description
    recipe.servings = content.servings
    recipe.prep_minutes = content.prep_minutes
    recipe.cook_minutes = content.cook_minutes
    recipe.instructions = list(content.instructions)
    recipe.notes = list(content.notes)
    recipe.ingredients = ingredient_rows(content)


def create_recipe(db: Session, owner_id: uuid.UUID, content: RecipeContent) -> Recipe:
    """Save a new recipe. Its slug comes from the title and never changes afterwards."""
    attempts = 5
    while True:
        attempts -= 1
        recipe = Recipe(owner_id=owner_id, slug=_free_slug(db, owner_id, content.title))
        _fill(recipe, content)
        try:
            with db.begin_nested():
                db.add(recipe)
        except IntegrityError:  # another request took the slug in the meantime
            if not attempts:
                raise
            continue
        db.commit()
        return recipe


def update_recipe(
    db: Session,
    owner_id: uuid.UUID,
    recipe_id: uuid.UUID,
    content: RecipeContent,
    *,
    version: int | None = None,
) -> Recipe:
    """Replace the recipe's whole content. Its slug and photo stay.

    With `version`, only if that is still the recipe's version; raises `OutOfDate` otherwise.
    """
    recipe = _lock_recipe(db, owner_id, recipe_id)
    if version is not None and version != recipe.version:
        raise OutOfDate
    # The old lines go first: a new line in an old one's position would otherwise be merged with it.
    recipe.ingredients = []
    db.flush()
    _fill(recipe, content)
    recipe.version += 1
    recipe.updated_at = func.now()  # also when only the lines changed
    db.commit()
    return recipe


def delete_recipe(db: Session, owner_id: uuid.UUID, recipe_id: uuid.UUID) -> None:
    """Delete the recipe for good, with its lines and photo."""
    db.delete(_lock_recipe(db, owner_id, recipe_id))
    db.commit()


def set_photo(db: Session, owner_id: uuid.UUID, recipe_id: uuid.UUID, upload: bytes) -> None:
    """Store the uploaded image as the recipe's photo, in place of any earlier one.

    Raises `photos.PhotoError` when the file can't be used.
    """
    photo = prepare_photo(upload)
    _lock_recipe(db, owner_id, recipe_id)
    values = {"content_type": STORED_TYPE, "data": photo}
    db.execute(
        insert(RecipeImage)
        .values(recipe_id=recipe_id, **values)
        .on_conflict_do_update(
            index_elements=[RecipeImage.recipe_id], set_={**values, "updated_at": func.now()}
        )
    )
    db.commit()


def remove_photo(db: Session, owner_id: uuid.UUID, recipe_id: uuid.UUID) -> None:
    """Remove the recipe's photo; fine when it has none."""
    _lock_recipe(db, owner_id, recipe_id)
    db.execute(delete(RecipeImage).where(RecipeImage.recipe_id == recipe_id))
    db.commit()
