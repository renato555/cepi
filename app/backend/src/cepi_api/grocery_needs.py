"""What a recipe needs, and adding that to the groceries. See docs/plans/simplify.md."""

import uuid
from typing import Annotated, NamedTuple

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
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
    everything,
    household_items,
    item_name,
)
from cepi_api.ingredients import WRITE_CONFIG
from cepi_api.models import Grocery, Recipe, User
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
    """What the member chose. What isn't named is added unless it is at home or optional."""

    model_config = WRITE_CONFIG

    take: list[Pick] = Field(default=[], max_length=MAX_ITEMS)
    leave: list[Pick] = Field(default=[], max_length=MAX_ITEMS)


class Need(BaseModel):
    """An item that a recipe needs."""

    name: str
    amounts: list[Amount] = Field(description="Empty when the recipe doesn't say how much.")
    optional: bool = Field(description="The recipe can do without.")
    at_home: bool = Field(description="The household has it, but CEPI doesn't know how much.")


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


def _at_home(db: Session, user: User) -> set[str]:
    rows = household_items(user.id).where(~Grocery.to_buy).with_only_columns(Grocery.name)
    return set(db.scalars(rows))


def _add(groceries: Groceries, needs: Needs, picks: Picks) -> None:
    at_home = {name for name, item in groceries.items.items() if not item.to_buy}
    take = {Line(pick.name, pick.optional) for pick in picks.take}
    leave = {Line(pick.name, pick.optional) for pick in picks.leave}
    for line, amounts in needs.items():
        wanted = line in take or not (line.optional or line.name in at_home)
        if wanted and line not in leave:
            groceries.need(line.name, amounts)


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
    at_home = _at_home(db, user)
    return [
        Need(
            name=line.name,
            amounts=as_list(needs[line]),
            optional=line.optional,
            at_home=line.name in at_home,
        )
        for line in sorted(needs)
    ]


def add_recipe(db: Session, user: User, recipe_id: uuid.UUID, servings: int, picks: Picks) -> None:
    """Adds what the recipe needs, every time."""
    groceries = Groceries(db, user.id)
    _add(groceries, _needs_of(_readable(db, user, recipe_id), servings), picks)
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
