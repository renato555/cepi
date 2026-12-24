"""What a recipe needs, and adding that to the groceries. What the household leaves out, because it
has it, is remembered and isn't selected at first the next time. See docs/plans/simplify.md."""

import uuid
from typing import Annotated, NamedTuple

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.groceries import (
    MAX_ITEMS,
    AllGroceries,
    Amount,
    Amounts,
    Groceries,
    ItemName,
    add_up,
    as_list,
    by_name,
    everything,
    item_name,
    read_left_out,
)
from cepi_api.ingredients import WRITE_CONFIG
from cepi_api.models import LeftOutItem, Recipe, User
from cepi_api.recipes import can_read
from cepi_api.saving import RecipeNotFound, Servings

router = APIRouter(prefix="/api/groceries")

DbSession = Annotated[Session, Depends(get_session)]


class Pick(BaseModel):
    """One line of what is needed, as it was shown."""

    model_config = WRITE_CONFIG

    name: ItemName
    optional: bool = False


class Picks(BaseModel):
    """What the member chose. What isn't named is added unless it was left out last time or is
    optional."""

    model_config = WRITE_CONFIG

    take: list[Pick] = Field(default=[], max_length=MAX_ITEMS)
    leave: list[Pick] = Field(default=[], max_length=MAX_ITEMS)


class Need(BaseModel):
    """An item that a recipe needs."""

    name: str
    amounts: list[Amount] = Field(description="Empty when the recipe doesn't say how much.")
    optional: bool = Field(description="The recipe can do without.")
    left_out: bool = Field(
        description="The household left it out the last time: it probably has it."
    )


class Line(NamedTuple):
    """An item, and whether the recipe can do without."""

    name: str
    optional: bool


Needs = dict[Line, Amounts]


def _needs_of(recipe: Recipe, servings: int) -> Needs:
    """What cooking so many servings takes. A range counts with its upper number."""
    needs: Needs = {}
    for row in recipe.ingredients:
        line = Line(item_name(row.item), row.optional)
        amounts = {}
        if row.amount is not None:
            amount = (row.amount_max or row.amount) * servings / recipe.servings
            amounts = {row.unit: round(amount, 6)}
        needs[line] = add_up(needs.get(line, {}), amounts)
    return needs


def _add(groceries: Groceries, needs: Needs, picks: Picks, left_out: set[str]) -> set[str]:
    """Returns what the recipe can't do without and wasn't added."""
    take = {Line(pick.name, pick.optional) for pick in picks.take}
    leave = {Line(pick.name, pick.optional) for pick in picks.leave}
    left = set()
    for line, amounts in needs.items():
        wanted = line in take or not (line.optional or line.name in left_out)
        if wanted and line not in leave:
            groceries.need(line.name, amounts)
        elif not line.optional:
            left.add(line.name)
    return left


def _remember(groceries: Groceries, needs: Needs, left: set[str], left_out: set[str]) -> None:
    """The next recipe starts with this. What this one doesn't need stays as it was."""
    db, household_id = groceries.db, groceries.household_id
    added = {line.name for line in needs if not line.optional} - left
    db.execute(
        delete(LeftOutItem).where(
            LeftOutItem.household_id == household_id, LeftOutItem.name.in_(added)
        )
    )
    db.add_all(LeftOutItem(household_id=household_id, name=name) for name in left - left_out)


def _readable(db: Session, user: User, recipe_id: uuid.UUID) -> Recipe:
    recipe = db.scalar(
        select(Recipe)
        .where(Recipe.id == recipe_id, can_read(user.id))
        .options(selectinload(Recipe.ingredients))
    )
    if recipe is None:
        raise RecipeNotFound
    return recipe


def recipe_needs(db: Session, user: User, recipe_id: uuid.UUID, servings: int) -> list[Need]:
    needs = _needs_of(_readable(db, user, recipe_id), servings)
    left_out = set(read_left_out(db, user.id))
    return [
        Need(
            name=line.name,
            amounts=as_list(needs[line]),
            optional=line.optional,
            left_out=line.name in left_out and not line.optional,
        )
        for line in sorted(needs, key=lambda line: (by_name(line.name), line.optional))
    ]


def add_recipe(db: Session, user: User, recipe_id: uuid.UUID, servings: int, picks: Picks) -> None:
    """Adds what the recipe needs, every time."""
    groceries = Groceries(db, user.id)
    needs = _needs_of(_readable(db, user, recipe_id), servings)
    left_out = set(read_left_out(db, user.id))
    left = _add(groceries, needs, picks, left_out)
    _remember(groceries, needs, left, left_out)
    groceries.save()


# --- routes ---------------------------------------------------------------------------------------


class CookedRecipe(Picks):
    servings: Servings


@router.get("/recipes/{recipe_id}")
def get_recipe_needs(
    recipe_id: uuid.UUID,
    servings: Annotated[int, Query(ge=1, le=100)],
    user: CurrentUser,
    db: DbSession,
) -> list[Need]:
    return recipe_needs(db, user, recipe_id, servings)


@router.post("/recipes/{recipe_id}")
def add_recipe_needs(
    recipe_id: uuid.UUID, cooked: CookedRecipe, user: CurrentUser, db: DbSession
) -> AllGroceries:
    add_recipe(db, user, recipe_id, cooked.servings, cooked)
    return everything(db, user)
