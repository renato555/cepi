"""What recipes need, and adding that to the groceries. What the household leaves out, because it
has it, is remembered and isn't selected at first the next time. See docs/plans/simplify.md."""

import uuid
from collections.abc import Collection, Iterable, Sequence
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
    Changed,
    Groceries,
    GroceryChanges,
    ItemName,
    add_up,
    as_list,
    by_name,
    everything,
    item_name,
    make_changes,
    read_left_out,
)
from cepi_api.ingredients import WRITE_CONFIG
from cepi_api.models import LeftOutItem, Recipe, UsedChecklist, User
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


class ToCook(NamedTuple):
    recipe: Recipe
    servings: int


def _needs_of(cooking: Iterable[ToCook]) -> Needs:
    """What cooking all of it takes. A range counts with its upper number."""
    needs: Needs = {}
    for recipe, servings in cooking:
        for row in recipe.ingredients:
            line = Line(item_name(row.item), row.optional)
            amounts = {}
            if row.amount is not None:
                amount = (row.amount_max or row.amount) * servings / recipe.servings
                amounts = {row.unit: round(amount, 6)}
            needs[line] = add_up(needs.get(line, {}), amounts)
    return needs


def _add(
    groceries: Groceries, needs: Needs, picks: Picks, left_out: set[str]
) -> tuple[set[str], set[str]]:
    """Returns what was added, and what the recipes can't do without and wasn't added."""
    take = {Line(pick.name, pick.optional) for pick in picks.take}
    leave = {Line(pick.name, pick.optional) for pick in picks.leave}
    added, left = set(), set()
    for line, amounts in needs.items():
        wanted = line in take or not (line.optional or line.name in left_out)
        if wanted and line not in leave:
            groceries.need(line.name, amounts)
            added.add(line.name)
        elif not line.optional:
            left.add(line.name)
    return added, left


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


def needs_for(db: Session, user: User, cooking: Iterable[ToCook]) -> list[Need]:
    """What all of it takes together, by name."""
    needs = _needs_of(cooking)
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


def _add_needs(groceries: Groceries, user: User, cooking: Iterable[ToCook], picks: Picks):
    needs = _needs_of(cooking)
    left_out = set(read_left_out(groceries.db, user.id))
    added, left = _add(groceries, needs, picks, left_out)
    _remember(groceries, needs, left, left_out)
    return added


def add_recipe(db: Session, user: User, recipe_id: uuid.UUID, servings: int, picks: Picks) -> None:
    """Adds what the recipe needs, every time."""
    groceries = Groceries(db, user.id)
    _add_needs(groceries, user, [ToCook(_readable(db, user, recipe_id), servings)], picks)
    groceries.save()


class RecipesAdded(NamedTuple):
    added: set[str]
    # What the recipes need and wasn't added: it is optional, or was left out.
    not_added: set[str]


def add_recipes(
    db: Session,
    user: User,
    cooking: Sequence[ToCook],
    changes: GroceryChanges,
    *,
    take: Collection[str],
    leave: Collection[str],
) -> tuple[RecipesAdded, Changed]:
    """Adds what the recipes need, but for what was left out the last time or is optional and isn't
    in `take`, and makes these changes, in one go."""
    groceries = Groceries(db, user.id)
    needed = {line.name for line in _needs_of(cooking)}
    added = _add_needs(groceries, user, cooking, _picks(take, leave))
    done = make_changes(groceries, changes)
    groceries.save()
    return RecipesAdded(added, needed - added), done


def _picks(take: Collection[str], leave: Collection[str]) -> Picks:
    """By name alone, whether the recipes can do without or not."""

    def lines(names: Collection[str]) -> list[Pick]:
        return [Pick(name=name, optional=optional) for name in names for optional in (False, True)]

    # Not checked again: twice as many as names.
    return Picks.model_construct(take=lines(take), leave=lines(leave))


class AtHome(BaseModel):
    """An item on the list that the household has after all."""

    model_config = WRITE_CONFIG

    name: ItemName
    version: int = Field(description="The item's, when it was shown.")


class SavedChecklist(NamedTuple):
    added: list[str]
    removed: list[str]


def save_checklist(
    db: Session,
    user: User,
    checklist_id: uuid.UUID,
    cooking: Sequence[ToCook],
    *,
    take: Collection[str],
    leave: Collection[str],
    usual: Collection[str],
    at_home: Sequence[AtHome],
) -> SavedChecklist | None:
    """Adds what the recipes need and these usual items, and removes what is at home, in one go and
    only once: None when this checklist was saved before. What is at home counts as left out."""
    groceries = Groceries(db, user.id)
    key = (groceries.household_id, checklist_id)
    if db.get(UsedChecklist, key) is not None:
        return None
    db.add(UsedChecklist(household_id=key[0], id=key[1]))
    # First, so that nothing that is added now is removed.
    removed = set()
    for each in at_home:
        item = groceries.items.get(each.name)
        # Someone needs more of it since, or it was ticked off: that stays.
        if item is not None and item.to_buy and item.version == each.version:
            groceries.remove(each.name)
            removed.add(each.name)
    left_out = set(read_left_out(db, user.id))
    db.add_all(
        LeftOutItem(household_id=groceries.household_id, name=name) for name in removed - left_out
    )
    db.flush()
    added = _add_needs(groceries, user, cooking, _picks(take, leave))
    for name in usual:
        # To buy already, there is no more needed of it: nobody said how much.
        if not (name in groceries.items and groceries.items[name].to_buy):
            groceries.need(name, {})
            added.add(name)
    groceries.save()
    return SavedChecklist(sorted(added, key=by_name), sorted(removed, key=by_name))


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
    return needs_for(db, user, [ToCook(_readable(db, user, recipe_id), servings)])


@router.post("/recipes/{recipe_id}")
def add_recipe_needs(
    recipe_id: uuid.UUID, cooked: CookedRecipe, user: CurrentUser, db: DbSession
) -> AllGroceries:
    add_recipe(db, user, recipe_id, cooked.servings, cooked)
    return everything(db, user)
