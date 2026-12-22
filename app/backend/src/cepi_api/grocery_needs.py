"""What planned meals and recipes need, and adding that to the groceries.

A planned meal only remembers that it was added (`PlannedMeal.in_groceries`), so that adding the
same days again adds nothing. The groceries don't follow what happens to it later. The API's routes
and the MCP's tools call the same functions. See docs/plans/simplify.md.
"""

import uuid
from collections.abc import Iterable, Mapping
from datetime import date
from typing import Annotated, NamedTuple

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, select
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
from cepi_api.log import Day
from cepi_api.models import Grocery, PlannedMeal, Recipe, User
from cepi_api.plan import MAX_DAYS, ServingsToCook
from cepi_api.recipes import can_read
from cepi_api.saving import RecipeNotFound

router = APIRouter(prefix="/api/groceries")

DbSession = Annotated[Session, Depends(get_session)]

# More than there can be items: two weeks of recipes can need more than what fits.
MAX_PICKS = 3 * MAX_ITEMS


class Pick(BaseModel):
    """One line of what is needed, as it was shown."""

    model_config = WRITE_CONFIG

    name: ItemName
    optional: bool = False


class Picks(BaseModel):
    """What the member chose. What isn't named is added unless it is at home or optional."""

    model_config = WRITE_CONFIG

    take: list[Pick] = Field(default=[], max_length=MAX_PICKS)
    leave: list[Pick] = Field(default=[], max_length=MAX_PICKS)


class Need(BaseModel):
    """An item that meals or a recipe need."""

    name: str
    amounts: list[Amount] = Field(description="Empty when the recipes don't say how much.")
    optional: bool = Field(description="The recipes can do without.")
    at_home: bool = Field(description="The household has it, but CEPI doesn't know how much.")
    meals: list[str] = Field(description="The titles of what needs it.")


class Line(NamedTuple):
    """An item, and whether the recipes can do without."""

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


def _describe(all_needs: Iterable[tuple[str, Needs]], at_home: set[str]) -> list[Need]:
    amounts: Needs = {}
    titles: dict[Line, dict[str, None]] = {}
    for title, needs in all_needs:
        for line, needed in needs.items():
            amounts[line] = add_up(amounts.get(line, {}), needed)
            titles.setdefault(line, {})[title] = None
    return [
        Need(
            name=line.name,
            amounts=as_list(amounts[line]),
            optional=line.optional,
            at_home=line.name in at_home,
            meals=list(titles[line]),
        )
        for line in sorted(amounts)
    ]


def _at_home(db: Session, user: User) -> set[str]:
    rows = household_items(user.id).where(~Grocery.to_buy).with_only_columns(Grocery.name)
    return set(db.scalars(rows))


class Adding(NamedTuple):
    """What was added to the groceries and what was left out, by item."""

    added: dict[str, Amounts]
    left_out: dict[str, Amounts]


def _add(groceries: Groceries, all_needs: Iterable[Needs], picks: Picks) -> Adding:
    # As it is before anything is added: two meals that need the same thing are treated alike.
    at_home = {name for name, item in groceries.items.items() if not item.to_buy}
    take = {Line(pick.name, pick.optional) for pick in picks.take}
    leave = {Line(pick.name, pick.optional) for pick in picks.leave}
    done = Adding({}, {})
    for needs in all_needs:
        for line, amounts in needs.items():
            wanted = line in take or not (line.optional or line.name in at_home)
            if wanted and line not in leave:
                groceries.need(line.name, amounts)
                total = done.added
            else:
                total = done.left_out
            total[line.name] = add_up(total.get(line.name, {}), amounts)
    return done


# --- from a recipe --------------------------------------------------------------------------------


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
    recipe = _readable(db, user, recipe_id)
    return _describe([(recipe.title, _needs_of(recipe, servings))], _at_home(db, user))


def add_recipe(db: Session, user: User, recipe_id: uuid.UUID, servings: int, picks: Picks) -> None:
    """Adds what the recipe needs, planned or not, every time."""
    groceries = Groceries(db, user.id)
    _add(groceries, [_needs_of(_readable(db, user, recipe_id), servings)], picks)
    groceries.save()


# --- from the plan --------------------------------------------------------------------------------


class MealName(BaseModel):
    day: date
    title: str


class UnknownMeal(MealName):
    recipe_unavailable: bool = Field(
        description="It was planned from a recipe that is gone or that the user can't read; "
        "otherwise it is only a text."
    )


class PlanNeeds(BaseModel):
    """What the meals of some days need that wasn't added yet. Leftovers need nothing."""

    meals: list[MealName] = Field(description="The meals that need it.")
    needs: list[Need]
    already_added: list[MealName]
    unknown: list[UnknownMeal] = Field(description="Meals whose ingredients aren't known.")


class DayMeals(NamedTuple):
    """The meals of some days that aren't leftovers."""

    new: list[tuple[PlannedMeal, Recipe]]
    already_added: list[MealName]
    unknown: list[UnknownMeal]

    def names(self) -> list[MealName]:
        return [MealName(day=meal.day, title=recipe.title) for meal, recipe in self.new]


def _day_meals(db: Session, user: User, days: Iterable[date]) -> DayMeals:
    rows = db.execute(
        select(PlannedMeal, Recipe)
        .join(User, User.household_id == PlannedMeal.household_id)
        .outerjoin(Recipe, and_(Recipe.id == PlannedMeal.recipe_id, can_read(user.id)))
        .where(
            User.id == user.id,
            PlannedMeal.day.in_(set(days)),
            PlannedMeal.removed_at.is_(None),
            ~PlannedMeal.leftovers,
        )
        .order_by(PlannedMeal.day, PlannedMeal.created_at, PlannedMeal.id)
        .options(selectinload(Recipe.ingredients))
    )
    found = DayMeals([], [], [])
    for meal, recipe in rows:
        name = {"day": meal.day, "title": recipe.title if recipe else meal.title}
        if meal.in_groceries:
            found.already_added.append(MealName(**name))
        elif recipe is None:
            found.unknown.append(UnknownMeal(**name, recipe_unavailable=meal.from_recipe))
        else:
            found.new.append((meal, recipe))
    return found


def _all_needs(meals: DayMeals) -> list[tuple[str, Needs]]:
    return [(recipe.title, _needs_of(recipe, meal.servings)) for meal, recipe in meals.new]


def plan_needs(db: Session, user: User, days: Iterable[date]) -> PlanNeeds:
    meals = _day_meals(db, user, days)
    return PlanNeeds(
        meals=meals.names(),
        needs=_describe(_all_needs(meals), _at_home(db, user)),
        already_added=meals.already_added,
        unknown=meals.unknown,
    )


class ItemAmounts(BaseModel):
    name: str
    amounts: list[Amount]


class AddedDays(NamedTuple):
    meals: list[MealName]
    added: list[ItemAmounts]
    left_out: list[ItemAmounts]
    already_added: list[MealName]
    unknown: list[UnknownMeal]


def _item_amounts(items: Mapping[str, Amounts]) -> list[ItemAmounts]:
    return [ItemAmounts(name=name, amounts=as_list(amounts)) for name, amounts in items.items()]


def add_planned_days(db: Session, user: User, days: Iterable[date], picks: Picks) -> AddedDays:
    """Adds what the meals of these days need, except of those that were added before."""
    groceries = Groceries(db, user.id)
    meals = _day_meals(db, user, days)
    names = meals.names()
    done = _add(groceries, (needs for _, needs in _all_needs(meals)), picks)
    for meal, _ in meals.new:
        meal.in_groceries = True
    groceries.save()
    return AddedDays(
        names,
        _item_amounts(done.added),
        _item_amounts(done.left_out),
        meals.already_added,
        meals.unknown,
    )


# --- routes ---------------------------------------------------------------------------------------


class PlannedDays(Picks):
    days: list[Day] = Field(min_length=1, max_length=MAX_DAYS)


class CookedRecipe(Picks):
    servings: ServingsToCook


@router.get("/planned")
def get_plan_needs(
    day: Annotated[list[Day], Query(min_length=1, max_length=MAX_DAYS)],
    user: CurrentUser,
    db: DbSession,
) -> PlanNeeds:
    return plan_needs(db, user, day)


@router.post("/planned")
def add_days(planned: PlannedDays, user: CurrentUser, db: DbSession) -> AllGroceries:
    add_planned_days(db, user, planned.days, planned)
    return everything(db, user)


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
