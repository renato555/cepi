"""Writing recipes: the check a recipe must pass, and the functions that save, change and delete.

The API's routes and the MCP's tools call these. Each one takes the owner, touches only their
recipes, and commits. See docs/plans/recipe-editor.md, Solution → API and save logic.
"""

import json
import uuid
from collections.abc import Iterable, Sequence
from typing import IO, Annotated, Self

from pydantic import BaseModel, Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from cepi_api.addresses import new_code
from cepi_api.ingredients import (
    MAX_LINES,
    WRITE_CONFIG,
    NewIngredientEntry,
    NewIngredientGroup,
    Storable,
)
from cepi_api.language import Language
from cepi_api.meals import SuitedMeals
from cepi_api.models import PublicDish, Recipe, RecipeImage, RecipeIngredient
from cepi_api.nutrition import NUTRIENTS, Nutrition, values_of, write_values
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


class RecipeTooLong(ValueError):
    """A change would make the recipe too long. Nothing was written."""

    def __init__(self) -> None:
        super().__init__(
            f"The recipe would be too long: at most {MAX_CHARACTERS} characters altogether."
        )


Servings = Annotated[int, Field(strict=True, ge=1, le=MAX_SERVINGS)]
Ingredients = Annotated[list[NewIngredientEntry], Field(min_length=1, max_length=MAX_LINES)]
Instructions = Annotated[list[Paragraph], Field(min_length=1, max_length=100)]
Notes = Annotated[list[Paragraph], Field(max_length=100)]

_BOTH = PydanticCustomError(
    "nutrition_and_removal", "Either set the nutrition or remove it, not both"
)


def _check_lines(entries: Sequence[NewIngredientEntry]) -> None:
    if len(ingredient_rows(entries)) > MAX_LINES:
        raise PydanticCustomError(
            "too_many_lines",
            "A recipe can have at most {max_lines} ingredient lines",
            {"max_lines": MAX_LINES},
        )


class RecipeContent(BaseModel):
    """Everything a recipe says, as it is written. The descriptions say how to write one."""

    model_config = WRITE_CONFIG

    language: Language = Field(
        description="The language the whole recipe is written in, from its title to its notes, "
        "item names and group headings included: 'en' for English, 'hr' for Croatian.",
    )
    title: Title = Field(
        description="The full name of the dish: in English in title case, in Croatian with only "
        "the first word and names capitalised. Be specific: prefer 'Spaghetti alla Carbonara' over "
        "'Pasta'.",
    )
    description: Description = Field(
        default="",
        description="One-line summary of the dish. Capture the essence: key flavour profile, "
        "origin, or what makes it special. Empty when there is nothing to say.",
        examples=["A rich Roman pasta made with eggs, guanciale, and Pecorino — no cream."],
    )
    servings: Servings = Field(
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
    ingredients: Ingredients = Field(
        description="Every ingredient in the order it is used. Recipes with distinct components "
        "group their lines instead of using one flat list.",
    )
    instructions: Instructions = Field(
        description="One step per item, without step numbers. Each step describes a single action "
        "or a tightly related set of actions. Include sensory cues (colour, texture, smell) to "
        "help the cook know when something is done. Mention temperatures and timings explicitly. "
        "Assume the reader is a competent home cook but not a professional.",
    )
    notes: Notes = Field(
        default=[],
        description="Left out when there is nothing to add. Anything that helps the cook succeed "
        "or adapt the recipe: substitutions for hard-to-find ingredients, make-ahead or storage "
        "instructions, common mistakes and how to avoid them, scaling advice if it does not scale "
        "linearly, suggested pairings or serving ideas.",
    )
    meals: SuitedMeals | None = Field(
        default=None,
        description="The meals people would eat the dish for, one or several: a filling main dish "
        "often suits lunch and dinner, porridge only breakfast. Always include it when you write "
        "a recipe. Left out of a change, the recipe keeps the meals it has.",
        examples=[["lunch", "dinner"]],
    )
    nutrition: Nutrition | None = Field(
        default=None,
        description="What one serving contains, estimated from the ingredient lines and the "
        "servings. Always include it when you write a recipe. Left out of a change, the recipe "
        "keeps the values it has.",
    )

    @model_validator(mode="after")
    def _check_size(self) -> Self:
        _check_lines(self.ingredients)
        if len(self.model_dump_json()) > MAX_CHARACTERS:
            raise PydanticCustomError(
                "recipe_too_long",
                "The recipe is too long: at most {max_characters} characters altogether",
                {"max_characters": MAX_CHARACTERS},
            )
        return self


class RecipeChange(RecipeContent):
    """The whole content of a saved recipe, as it should be from now on."""

    nutrition_confirmed: bool = Field(
        default=False,
        description="True only when the nutrition was checked against the ingredients and servings "
        "of this very save and its values are still right. Without it, unchanged values are marked "
        "as outdated when the ingredients or servings change.",
    )
    remove_nutrition: bool = Field(
        default=False,
        description="True takes the nutrition out of the recipe, when the person asked for that.",
    )

    @model_validator(mode="after")
    def _check_removal(self) -> Self:
        if self.remove_nutrition and self.nutrition is not None:
            raise _BOTH
        return self


class RecipePatch(BaseModel):
    """What to change in a saved recipe. Send only the parts that change; the rest stays. Each part
    is written like in a new recipe."""

    model_config = WRITE_CONFIG

    language: Language | None = Field(
        default=None,
        description="Only to correct it, or together with every text in the other language.",
    )
    title: Title | None = None
    description: Description | None = None
    servings: Servings | None = Field(
        default=None, description="Changing it doesn't scale the ingredient lines: send those too."
    )
    prep_minutes: Minutes | None = None
    cook_minutes: Minutes | None = None
    ingredients: Ingredients | None = Field(
        default=None, description="All lines as they should be, also those that stay."
    )
    instructions: Instructions | None = Field(
        default=None, description="All steps as they should be, also those that stay."
    )
    notes: Notes | None = Field(
        default=None, description="All notes as they should be; an empty list removes them."
    )
    meals: SuitedMeals | None = Field(
        default=None,
        description="All meals it suits, as they should be; an empty list removes them.",
    )
    nutrition: Nutrition | None = Field(
        default=None,
        description="Your estimate for one serving of the recipe as it is after this change. "
        "Sending the values it already has confirms them. Always send it when the ingredients or "
        "servings change; without it the values it has are marked as outdated.",
    )
    remove_nutrition: bool = Field(
        default=False,
        description="True takes the nutrition out of the recipe, when the person asked for that.",
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.ingredients is not None:
            _check_lines(self.ingredients)
        if self.remove_nutrition and self.nutrition is not None:
            raise _BOTH
        return self

    @property
    def nutrition_confirmed(self) -> bool:
        """Whoever sends values says that they are right for what this save says."""
        return self.nutrition is not None


def ingredient_rows(entries: Sequence[NewIngredientEntry]) -> list[RecipeIngredient]:
    """The recipe's lines as table rows, in order; groups become each line's heading."""
    rows = []
    for entry in entries:
        grouped = isinstance(entry, NewIngredientGroup)
        for line in entry.items if grouped else [entry]:
            rows.append(
                RecipeIngredient(group_name=entry.group if grouped else None, **line.model_dump())
            )
    return rows


# --- save, change, delete -----------------------------------------------------------------------


def lock_recipe(db: Session, owner_id: uuid.UUID, recipe_id: uuid.UUID) -> Recipe:
    """The owner's recipe, locked so that two writes to it come one after the other."""
    recipe = db.scalar(
        select(Recipe).where(Recipe.id == recipe_id, Recipe.owner_id == owner_id).with_for_update()
    )
    if recipe is None:
        raise RecipeNotFound
    return recipe


_PLAIN_FIELDS = (
    "language",
    "title",
    "description",
    "servings",
    "prep_minutes",
    "cook_minutes",
    "instructions",
    "notes",
    "meals",
)


def _fill(recipe: Recipe, content: RecipeContent | RecipePatch) -> None:
    """Writes the parts that `content` has: a `RecipePatch` can leave any out, others the meals."""
    for field in _PLAIN_FIELDS:
        if (value := getattr(content, field)) is not None:
            setattr(recipe, field, value)
    if content.ingredients is not None:
        recipe.ingredients = ingredient_rows(content.ingredients)


def _set_nutrition(recipe: Recipe, nutrition: Nutrition) -> None:
    write_values(recipe, values_of(nutrition))
    recipe.nutrition_outdated = False


def _nutrition_basis(recipe: Recipe) -> tuple:
    """What the nutrition is estimated from. The order of the lines and their headings don't
    matter for it."""
    lines = [
        (line.item, line.amount, line.amount_max, line.unit, line.note, bool(line.optional))
        for line in recipe.ingredients
    ]
    return recipe.servings, sorted(lines, key=repr)


def _change_nutrition(
    recipe: Recipe, change: RecipeChange | RecipePatch, *, basis_changed: bool
) -> None:
    """The rule for every save: values that stay as they were while what they were estimated from
    changed are outdated, until someone changes or confirms them."""
    if change.remove_nutrition:
        write_values(recipe, dict.fromkeys(NUTRIENTS))
        recipe.nutrition_outdated = False
    elif change.nutrition and values_of(change.nutrition) != values_of(recipe):
        _set_nutrition(recipe, change.nutrition)
    elif recipe.calories is None:
        pass  # there is none
    elif change.nutrition_confirmed:
        recipe.nutrition_outdated = False
    elif basis_changed:
        recipe.nutrition_outdated = True


def _length(recipe: Recipe) -> int:
    """About how many characters it has as JSON, as for `MAX_CHARACTERS`."""
    content = {field: getattr(recipe, field) for field in _PLAIN_FIELDS}
    lines = [
        {
            "group": line.group_name,
            "item": line.item,
            "amount": line.amount,
            "amount_max": line.amount_max,
            "unit": line.unit,
            "note": line.note,
            "optional": line.optional,
        }
        for line in recipe.ingredients
    ]
    return len(json.dumps([content, lines], ensure_ascii=False, separators=(",", ":")))


def _free_code(db: Session) -> str:
    """A code that no other recipe has."""
    code = new_code()
    while db.scalar(select(Recipe.id).where(Recipe.code == code)):
        code = new_code()
    return code


def _add(db: Session, recipe: Recipe) -> Recipe:
    recipe.code = _free_code(db)
    db.add(recipe)
    db.commit()
    return recipe


def create_recipe(db: Session, owner_id: uuid.UUID, content: RecipeContent) -> Recipe:
    """Save a new recipe."""
    recipe = Recipe(owner_id=owner_id)
    _fill(recipe, content)
    if content.nutrition:
        _set_nutrition(recipe, content.nutrition)
    return _add(db, recipe)


def copy_recipe(db: Session, owner_id: uuid.UUID, source: Recipe) -> Recipe:
    """Save the recipe as it is now, photo included, as a new one of this owner. The caller checks
    that they may read it. The two have nothing to do with each other afterwards."""
    copy = Recipe(
        owner_id=owner_id,
        language=source.language,
        title=source.title,
        description=source.description,
        servings=source.servings,
        prep_minutes=source.prep_minutes,
        cook_minutes=source.cook_minutes,
        instructions=list(source.instructions),
        notes=list(source.notes),
        meals=list(source.meals),
        ingredients=[
            RecipeIngredient(
                group_name=line.group_name,
                item=line.item,
                amount=line.amount,
                amount_max=line.amount_max,
                unit=line.unit,
                note=line.note,
                optional=line.optional,
            )
            for line in source.ingredients
        ],
        nutrition_outdated=source.nutrition_outdated,
        **values_of(source),
    )
    if source.image:
        copy.image = RecipeImage(content_type=source.image.content_type, data=source.image.data)
    return _add(db, copy)


def update_recipe(
    db: Session,
    owner_id: uuid.UUID,
    recipe_id: uuid.UUID,
    change: RecipeChange | RecipePatch,
    *,
    version: int | None = None,
) -> Recipe:
    """Replace the recipe's whole content, or with a `RecipePatch` the parts it has. The code and
    photo stay, and so do the meals and the nutrition when the change doesn't mention them
    (`_change_nutrition`).

    With `version`, only if that is still the recipe's version; raises `OutOfDate` otherwise.
    """
    recipe = lock_recipe(db, owner_id, recipe_id)
    if version is not None and version != recipe.version:
        raise OutOfDate
    basis = _nutrition_basis(recipe)
    length = _length(recipe)
    if change.ingredients is not None:
        # The old lines go first: a new line in an old one's position would otherwise be merged
        # with it.
        recipe.ingredients = []
        db.flush()
    _fill(recipe, change)
    # Several changes of parts can add up.
    if isinstance(change, RecipePatch) and _length(recipe) > max(length, MAX_CHARACTERS):
        db.rollback()
        raise RecipeTooLong
    _change_nutrition(recipe, change, basis_changed=_nutrition_basis(recipe) != basis)
    recipe.version += 1
    recipe.updated_at = func.now()  # also when only the lines changed
    db.commit()
    return recipe


def save_public_dish(db: Session, key: str, versions: Iterable[RecipeContent]) -> None:
    """Save a public dish, with one version per language, or change what the one with this key says.
    Its addresses, photos and place in the list stay. Unlike the others this doesn't commit, so
    that `collection` can save many or none."""
    db.execute(insert(PublicDish).values(key=key).on_conflict_do_nothing())
    there = {
        recipe.language: recipe
        for recipe in db.scalars(select(Recipe).where(Recipe.dish_key == key).with_for_update())
    }
    for content in versions:
        if recipe := there.get(content.language):
            recipe.ingredients = []  # as in `update_recipe`
            db.flush()
            recipe.version += 1
        else:
            recipe = Recipe(dish_key=key, code=_free_code(db))
        _fill(recipe, content)
        if content.nutrition:
            _set_nutrition(recipe, content.nutrition)
        db.add(recipe)
        db.flush()


def set_dish_photo(db: Session, key: str, photo: bytes) -> None:
    """Store a photo that is ready (`photos.prepare_photo`) for a public dish, in place of any
    earlier one: the same for each of its versions."""
    values = {"content_type": STORED_TYPE, "data": photo}
    for recipe_id in db.scalars(select(Recipe.id).where(Recipe.dish_key == key)).all():
        db.execute(
            insert(RecipeImage)
            .values(recipe_id=recipe_id, **values)
            .on_conflict_do_update(
                index_elements=[RecipeImage.recipe_id], set_={**values, "updated_at": func.now()}
            )
        )
    db.commit()


def delete_recipe(db: Session, owner_id: uuid.UUID, recipe_id: uuid.UUID) -> None:
    """Delete the recipe for good, with its lines and photo."""
    db.delete(lock_recipe(db, owner_id, recipe_id))
    db.commit()


def set_photo(db: Session, owner_id: uuid.UUID, recipe_id: uuid.UUID, upload: IO[bytes]) -> None:
    """Store the uploaded image as the recipe's photo, in place of any earlier one.

    Raises `photos.PhotoError` when the file can't be used, and `photos.PhotosBusy` when others
    take too long.
    """
    db.commit()  # gives the connection back while the photo waits for its turn
    photo = prepare_photo(upload)
    lock_recipe(db, owner_id, recipe_id)
    values = {"content_type": STORED_TYPE, "data": photo}
    db.execute(
        insert(RecipeImage)
        .values(recipe_id=recipe_id, **values)
        .on_conflict_do_update(
            index_elements=[RecipeImage.recipe_id], set_={**values, "updated_at": func.now()}
        )
    )
    db.commit()


def add_photo(db: Session, owner_id: uuid.UUID, recipe_id: uuid.UUID, image: bytes) -> bool:
    """Store the image as the recipe's photo unless it has one by now; says whether it did.

    Raises `photos.PhotoError` when the image can't be used.
    """
    photo = prepare_photo(image, max_wait=60)  # it was paid for, and nobody waits for an answer
    lock_recipe(db, owner_id, recipe_id)
    added = db.scalar(
        insert(RecipeImage)
        .values(recipe_id=recipe_id, content_type=STORED_TYPE, data=photo)
        .on_conflict_do_nothing()
        .returning(RecipeImage.recipe_id)
    )
    db.commit()
    return added is not None


def remove_photo(db: Session, owner_id: uuid.UUID, recipe_id: uuid.UUID) -> None:
    """Remove the recipe's photo; fine when it has none."""
    lock_recipe(db, owner_id, recipe_id)
    db.execute(delete(RecipeImage).where(RecipeImage.recipe_id == recipe_id))
    db.commit()
