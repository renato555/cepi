"""The household's meal plan: meals on days, for every member to read and change.

It is one running calendar. A meal is a recipe, with the servings to cook or as leftovers, or free
text. The API's routes and the MCP's tools call the same functions. What happens to a plan when
someone joins or leaves is in `households`; adding what meals need to the groceries is in
`grocery_needs`. Logging a meal is the log's own work (`log`), and the plan never knows of it.
See docs/plans/meal-plan.md.
"""

import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal, NamedTuple, Self, get_args

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import and_, delete, func, select
from sqlalchemy.orm import Session

from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.households import hold_household_alone
from cepi_api.ingredients import WRITE_CONFIG, Storable
from cepi_api.log import Day, LinkedRecipe
from cepi_api.models import PlannedMeal, Recipe, User
from cepi_api.recipes import RecipeNutrition, can_read, nutrition_of
from cepi_api.saving import MAX_SERVINGS

router = APIRouter(prefix="/api/plan")

DbSession = Annotated[Session, Depends(get_session)]

# Together these keep what is read at once below what Claude Code takes from a tool (25,000 tokens).
MAX_DAYS = 14
MAX_MEALS_PER_DAY = 10
# Enough to replace everything in the days that can be read at once.
MAX_CHANGES = MAX_DAYS * MAX_MEALS_PER_DAY
# How long a removed meal can be brought back, at least.
KEEP_REMOVED = timedelta(hours=1)

Label = Literal["breakfast", "lunch", "dinner", "snack"]
# The order of a day; meals without a label come last.
LABELS: tuple[str | None, ...] = (*get_args(Label), None)


class PlanError(ValueError):
    """This change to the plan isn't possible and nothing was changed; the message says why."""


class NotInHousehold(PlanError):
    """Recipes that can't be planned: none of the household's members has them."""

    def __init__(self, recipe_ids: Iterable[uuid.UUID]) -> None:
        super().__init__(
            "Only recipes of your household can be planned, and this one isn't, or it is gone. "
            "If you have its public link, save a copy first and plan that."
        )
        self.recipe_ids = sorted(recipe_ids)


# --- writing --------------------------------------------------------------------------------------

MealText = Annotated[str, StringConstraints(min_length=1, max_length=200), Storable]
ServingsToCook = Annotated[int, Field(strict=True, ge=1, le=MAX_SERVINGS)]

_RECIPE = "The id of a saved recipe of someone in the household."
_TEXT = "A meal without a saved recipe, in a few words."
_SERVINGS = "How many servings of the recipe are cooked for this meal, for everyone together."
_LEFTOVERS = (
    "True when the recipe is eaten again from what an earlier meal cooked: nothing is cooked or "
    "bought for it, so it has no servings."
)


def _check_parts(
    recipe_id: uuid.UUID | None, text: str | None, servings: int | None, leftovers: bool | None
) -> None:
    if recipe_id is not None and text is not None:
        raise PydanticCustomError("recipe_and_text", "A meal is a recipe or a text, not both")
    if text is not None and (servings is not None or leftovers):
        raise PydanticCustomError(
            "text_with_servings", "Only a meal from a recipe has servings or can be leftovers"
        )
    if leftovers and servings is not None:
        raise PydanticCustomError(
            "leftovers_with_servings", "Leftovers aren't cooked again, so they have no servings"
        )


class NewMeal(BaseModel):
    """A meal to plan: a saved recipe (`recipe_id`) or anything else in words (`text`)."""

    model_config = WRITE_CONFIG

    day: Day
    label: Label | None = Field(
        default=None, description="Which meal of the day it is, when that is known."
    )
    recipe_id: uuid.UUID | None = Field(default=None, description=_RECIPE)
    text: MealText | None = Field(
        default=None, description=_TEXT, examples=["eating out", "lentil soup"]
    )
    servings: ServingsToCook | None = Field(
        default=None, description=f"{_SERVINGS} Left out, it is what the recipe makes."
    )
    leftovers: bool = Field(default=False, description=_LEFTOVERS)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.recipe_id is None and self.text is None:
            raise PydanticCustomError("nothing_planned", "A meal needs a recipe or a text")
        _check_parts(self.recipe_id, self.text, self.servings, self.leftovers)
        return self


class MealChange(BaseModel):
    """What to change in a planned meal; what is left out stays."""

    model_config = WRITE_CONFIG

    id: uuid.UUID = Field(description="The meal's id.")
    day: Day | None = Field(default=None, description="The day to move it to.")
    label: Label | Literal["none"] | None = Field(
        default=None, description="'none' takes the label away."
    )
    recipe_id: uuid.UUID | None = Field(
        default=None, description=f"{_RECIPE} It takes the place of what was planned."
    )
    text: MealText | None = Field(
        default=None, description=f"{_TEXT} It takes the place of what was planned."
    )
    servings: ServingsToCook | None = Field(default=None, description=_SERVINGS)
    leftovers: bool | None = Field(
        default=None, description=f"{_LEFTOVERS} False when it is cooked after all."
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_parts(self.recipe_id, self.text, self.servings, self.leftovers)
        return self


class PlanChanges(BaseModel):
    """Changes to some meals; all others stay as they are."""

    model_config = WRITE_CONFIG

    add: list[NewMeal] = Field(default=[], max_length=MAX_CHANGES)
    change: list[MealChange] = Field(default=[], max_length=MAX_CHANGES)
    remove: list[uuid.UUID] = Field(default=[], max_length=MAX_CHANGES)

    @model_validator(mode="after")
    def _check_ids(self) -> Self:
        ids = [change.id for change in self.change] + self.remove
        if len(set(ids)) < len(ids):
            raise PydanticCustomError("meal_twice", "Name each meal only once")
        return self


# --- reading --------------------------------------------------------------------------------------


class MealRecipe(LinkedRecipe):
    nutrition: RecipeNutrition | None = Field(
        description="An estimate of what one serving contains; null when the recipe has none."
    )


class Meal(BaseModel):
    id: uuid.UUID
    day: date
    label: Label | None
    title: str = Field(
        description="The recipe's title, or the text. When the recipe can't be read any more, the "
        "title it was planned under."
    )
    from_recipe: bool = Field(description="Whether it was planned from a recipe.")
    recipe: MealRecipe | None = Field(
        description="Null for a text, and when the recipe is gone or the user can't read it."
    )
    servings: int | None = Field(description="What to cook; null for leftovers and texts.")
    leftovers: bool


class PlannedDay(BaseModel):
    day: date
    meals: list[Meal] = Field(description="By label, then as they were added.")


def _describe(meal: PlannedMeal, recipe: Recipe | None) -> Meal:
    nutrition = recipe and nutrition_of(recipe)
    return Meal(
        id=meal.id,
        day=meal.day,
        label=meal.label,
        title=recipe.title if recipe else meal.title,
        from_recipe=meal.from_recipe,
        recipe=recipe
        and MealRecipe(
            id=recipe.id,
            address=recipe.address,
            nutrition=nutrition
            and RecipeNutrition(**nutrition.model_dump(), outdated=recipe.nutrition_outdated),
        ),
        servings=meal.servings,
        leftovers=meal.leftovers,
    )


def _meals(user: User):
    """Meals, each with its recipe if this person can read it. The caller says which meals."""
    return (
        select(PlannedMeal, Recipe)
        .outerjoin(Recipe, and_(Recipe.id == PlannedMeal.recipe_id, can_read(user.id)))
        .order_by(PlannedMeal.created_at, PlannedMeal.id)
    )


def read_plan(db: Session, user: User, first: date, last: date) -> list[PlannedDay]:
    """The days from `first` to `last` in the plan of the household this person is in now, also
    those without meals."""
    if last < first:
        raise PlanError("The last day is before the first one.")
    count = (last - first).days + 1
    if count > MAX_DAYS:
        raise PlanError(f"At most {MAX_DAYS} days can be read at once.")
    rows = db.execute(
        _meals(user)
        .join(User, User.household_id == PlannedMeal.household_id)
        .where(
            User.id == user.id,
            PlannedMeal.day.between(first, last),
            PlannedMeal.removed_at.is_(None),
        )
    )
    days: dict[date, list[Meal]] = {first + timedelta(days=n): [] for n in range(count)}
    for meal, recipe in rows:
        days[meal.day].append(_describe(meal, recipe))
    return [
        PlannedDay(day=day, meals=sorted(meals, key=lambda meal: LABELS.index(meal.label)))
        for day, meals in days.items()
    ]


# --- changing -------------------------------------------------------------------------------------


class Changed(NamedTuple):
    added: list[Meal]
    changed: list[Meal]
    removed: list[Meal]
    not_found: list[uuid.UUID]


def _hold_recipes(
    db: Session, user: User, recipe_ids: set[uuid.UUID]
) -> Mapping[uuid.UUID, Recipe]:
    """The recipes about to be planned. They can't be deleted until the transaction ends. Called
    before any meal is written: deleting a recipe takes the recipe first and its meals after it."""
    if not recipe_ids:
        return {}
    found = db.scalars(
        select(Recipe)
        .where(Recipe.id.in_(recipe_ids), can_read(user.id))
        .order_by(Recipe.id)
        .with_for_update(read=True, key_share=True, of=Recipe)
        .execution_options(populate_existing=True)
    )
    recipes = {recipe.id: recipe for recipe in found}
    if missing := recipe_ids - recipes.keys():
        raise NotInHousehold(missing)
    return recipes


def _plan_recipe(meal: PlannedMeal, recipe: Recipe) -> None:
    if meal.recipe_id != recipe.id:
        meal.in_groceries = False
    meal.title = recipe.title
    meal.recipe_id = recipe.id
    meal.from_recipe = True


def _set_portions(
    db: Session, user: User, meal: PlannedMeal, servings: int | None, leftovers: bool | None
) -> None:
    """A recipe that is cooked has servings, the recipe's own when nobody says; nothing else has."""
    if not meal.from_recipe:
        if servings is not None or leftovers:
            raise PlanError(
                "Only a meal from a recipe has servings or can be leftovers. Nothing was changed."
            )
        return
    if leftovers is not None:
        meal.leftovers = leftovers
    if meal.leftovers:
        if servings is not None:
            raise PlanError(
                f"“{meal.title}” is planned as leftovers, so it has no servings to cook. Nothing "
                "was changed."
            )
        meal.servings = None
    elif servings is not None:
        meal.servings = servings
    elif meal.servings is None:
        with db.no_autoflush:  # the meal isn't complete yet
            meal.servings = db.scalar(
                select(Recipe.servings).where(Recipe.id == meal.recipe_id, can_read(user.id))
            )
        if meal.servings is None:
            raise PlanError("Say how many servings to cook. Nothing was changed.")


def _change_meal(
    db: Session,
    user: User,
    meal: PlannedMeal,
    change: MealChange,
    recipes: Mapping[uuid.UUID, Recipe],
) -> None:
    if change.day is not None:
        meal.day = change.day
    if change.label is not None:
        meal.label = None if change.label == "none" else change.label
    if change.text is not None:
        meal.title = change.text
        meal.recipe_id = None
        meal.from_recipe = False
        meal.in_groceries = False
        meal.servings = None
        meal.leftovers = False
    elif change.recipe_id in recipes:
        _plan_recipe(meal, recipes[change.recipe_id])
    if change.servings is not None or change.leftovers is not None or change.recipe_id is not None:
        _set_portions(db, user, meal, change.servings, change.leftovers)


def _check_room(db: Session, household_id: uuid.UUID, days: set[date]) -> None:
    """Of the days that got a meal. Others can have more, from when joining brought meals along."""
    full = db.scalar(
        select(PlannedMeal.day)
        .where(
            PlannedMeal.household_id == household_id,
            PlannedMeal.day.in_(days),
            PlannedMeal.removed_at.is_(None),
        )
        .group_by(PlannedMeal.day)
        .having(func.count() > MAX_MEALS_PER_DAY)
        .order_by(PlannedMeal.day)
        .limit(1)
    )
    if full is not None:
        raise PlanError(
            f"A day can have at most {MAX_MEALS_PER_DAY} meals, and {full.isoformat()} would have "
            "more. Nothing was changed."
        )


def _describe_all(db: Session, user: User, ids: Sequence[uuid.UUID]) -> list[Meal]:
    rows = db.execute(_meals(user).where(PlannedMeal.id.in_(ids)))
    found = {meal.id: _describe(meal, recipe) for meal, recipe in rows}
    return [found[id] for id in ids]


def change_plan(db: Session, user: User, changes: PlanChanges) -> Changed:
    """Makes all the changes, except to meals that aren't there (any more). Raises `PlanError` when
    one isn't possible, and then makes none."""
    household_id = hold_household_alone(db, user.id)
    now = datetime.now(UTC)
    ids = [change.id for change in changes.change] + changes.remove
    meals = {
        meal.id: meal
        for meal in db.scalars(
            select(PlannedMeal).where(
                PlannedMeal.household_id == household_id,
                PlannedMeal.id.in_(ids),
                PlannedMeal.removed_at.is_(None),
            )
        )
    }
    # What a meal is already planned from stays, also when it could not be planned any more.
    wanted = {
        change.recipe_id
        for change in changes.change
        if change.id in meals and change.recipe_id != meals[change.id].recipe_id
    } | {new.recipe_id for new in changes.add}
    recipes = _hold_recipes(db, user, {id for id in wanted if id is not None})

    for id in changes.remove:
        if id in meals:
            meals[id].removed_at = now

    fuller: set[date] = set()
    for change in changes.change:
        if (meal := meals.get(change.id)) is not None:
            if change.day not in (None, meal.day):
                fuller.add(change.day)
            _change_meal(db, user, meal, change, recipes)

    added = []
    for number, new in enumerate(changes.add):
        meal = PlannedMeal(
            id=uuid.uuid4(),
            household_id=household_id,
            day=new.day,
            label=new.label,
            title=new.text,
            from_recipe=False,
            leftovers=False,
            in_groceries=False,
            # In the order they were named.
            created_at=now + timedelta(microseconds=number),
        )
        if new.recipe_id is not None:
            _plan_recipe(meal, recipes[new.recipe_id])
        _set_portions(db, user, meal, new.servings, new.leftovers)
        db.add(meal)
        added.append(meal.id)
        fuller.add(new.day)

    db.flush()
    _check_room(db, household_id, fuller)
    db.execute(
        delete(PlannedMeal).where(
            PlannedMeal.household_id == household_id, PlannedMeal.removed_at < now - KEEP_REMOVED
        )
    )
    done = Changed(
        added=_describe_all(db, user, added),
        changed=_describe_all(db, user, [c.id for c in changes.change if c.id in meals]),
        removed=_describe_all(db, user, [id for id in changes.remove if id in meals]),
        not_found=[id for id in ids if id not in meals],
    )
    db.commit()
    return done


def restore_meal(db: Session, user: User, meal_id: uuid.UUID) -> None:
    """Undoes a removal, soon after it. Fine when the meal is there again."""
    household_id = hold_household_alone(db, user.id)
    meal = db.scalar(
        select(PlannedMeal).where(
            PlannedMeal.household_id == household_id, PlannedMeal.id == meal_id
        )
    )
    if meal is None:
        raise PlanError("This meal can't be brought back any more. Add it again.")
    if meal.removed_at is not None:
        meal.removed_at = None
        db.flush()
        _check_room(db, household_id, {meal.day})
    db.commit()


# --- routes ---------------------------------------------------------------------------------------


class Plan(BaseModel):
    days: list[PlannedDay]


class ChangedPlan(BaseModel):
    """What a change did."""

    added: list[Meal]
    changed: list[Meal] = Field(description="As they are now.")
    removed: list[Meal] = Field(description="They can be restored for a while.")
    not_found: list[uuid.UUID] = Field(description="Meals to change or remove that aren't there.")


@router.get("")
def get_plan(first: Day, last: Day, user: CurrentUser, db: DbSession) -> Plan:
    return Plan(days=read_plan(db, user, first, last))


@router.patch("")
def patch_plan(changes: PlanChanges, user: CurrentUser, db: DbSession) -> ChangedPlan:
    return ChangedPlan(**change_plan(db, user, changes)._asdict())


@router.post("/{meal_id}/restore", status_code=204)
def restore(meal_id: uuid.UUID, user: CurrentUser, db: DbSession) -> None:
    restore_meal(db, user, meal_id)
