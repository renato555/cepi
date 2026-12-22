"""The household's shopping list, for every member to read and change: by hand, from planned days or
a recipe, and what happens once things are bought.

`shopping_items` has the rules for what is on the list and why. The API's routes and the MCP's tools
call the same functions. What happens to a list when someone joins or leaves is in `households`. See
docs/plans/shopping-list.md.
"""

import uuid
from collections.abc import Iterable, Mapping, Sequence
from datetime import date
from typing import Annotated, Literal, NamedTuple, Self

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, selectinload

from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.households import hold_household_alone
from cepi_api.ingredients import WRITE_CONFIG, IngredientLine, Storable, Unit
from cepi_api.log import Day
from cepi_api.models import (
    PantryItem,
    PlannedMeal,
    Recipe,
    RecipeIngredient,
    ShoppingChoice,
    ShoppingMeal,
    User,
)
from cepi_api.pantry import ItemName, Place, item_name, put_in_stock
from cepi_api.plan import MAX_DAYS, ServingsToCook
from cepi_api.recipes import can_read, is_in_household
from cepi_api.saving import RecipeNotFound
from cepi_api.sections import SECTIONS, Section, section_of
from cepi_api.shopping_items import (
    MAX_ITEMS,
    MAX_NOTE,
    Amounts,
    Followed,
    ListError,
    NeedKey,
    OpenList,
    add_up,
    choices,
    shown_amounts,
)

router = APIRouter(prefix="/api/shopping")

DbSession = Annotated[Session, Depends(get_session)]

# More than the list can have, because it can be longer after someone joined.
MAX_NAMED = 3 * MAX_ITEMS

Note = Annotated[str, Field(max_length=MAX_NOTE), Storable]
# Where something goes once it is bought; "none" keeps it out of the pantry.
BoughtPlace = Place | Literal["none"]


# --- reading --------------------------------------------------------------------------------------


class Amount(BaseModel):
    model_config = WRITE_CONFIG

    amount: float = Field(strict=True, ge=0.001, le=1_000_000)
    unit: Unit = Field(description="Convert kg to g, and l to ml. Things you count are 'piece'.")


class ListItem(BaseModel):
    id: uuid.UUID
    name: str
    amounts: list[Amount] = Field(
        description="They stand next to each other: units aren't converted. Empty when nobody said "
        "how much."
    )
    note: str = Field(description="Empty when there is none.")
    section: Section
    ticked: bool
    version: int = Field(description="Goes up when more is needed; a tick names it.")
    in_pantry: bool = Field(description="Whether the pantry keeps track of it, in any state.")
    place: BoughtPlace | None = Field(
        description="Where it went the last time that it was new to the pantry, or 'none' if it "
        "was kept out; null when nobody was asked yet."
    )


def _list(amounts: Mapping[str, float]) -> list[Amount]:
    return [Amount(amount=n, unit=unit) for unit, n in shown_amounts(amounts).items()]


def _household_id(db: Session, user_id: uuid.UUID) -> uuid.UUID:
    return db.scalars(select(User.household_id).where(User.id == user_id)).one()


def _pantry_states(db: Session, household_id: uuid.UUID) -> dict[str, str]:
    rows = db.execute(
        select(PantryItem.name, PantryItem.state).where(PantryItem.household_id == household_id)
    )
    return {name: state for name, state in rows}


def read_list(db: Session, user_id: uuid.UUID) -> list[ListItem]:
    """The list of the household this person is in now, by section and name."""
    household_id = _household_id(db, user_id)
    shopping = OpenList(db, household_id)
    known = choices(db, household_id)
    pantry = _pantry_states(db, household_id)
    items = []
    for name, item in shopping.items.items():
        choice = known.get(name)
        items.append(
            ListItem(
                id=item.id,
                name=name,
                amounts=_list(shopping.amounts(name)),
                note=item.note,
                section=(choice and choice.section) or section_of(name),
                ticked=item.ticked,
                version=item.version,
                in_pantry=name in pantry,
                place=choice and choice.place,
            )
        )
    return sorted(items, key=lambda item: (SECTIONS.index(item.section), item.name))


# --- by hand --------------------------------------------------------------------------------------

_NAME = IngredientLine.model_fields["item"].description
_NOTE = "Anything short that helps in the shop, such as a brand or a size."
_SECTION = "Where the shop has it. The household keeps this for the next time."


class NewItem(BaseModel):
    """An item to add. If the list has it already, the amount is added to it."""

    model_config = WRITE_CONFIG

    name: ItemName = Field(description=_NAME, examples=["egg", "dish soap"])
    amount: float | None = Field(default=None, strict=True, ge=0.001, le=1_000_000)
    unit: Unit | None = Field(
        default=None,
        description="Present exactly when `amount` is. " + Amount.model_fields["unit"].description,
    )
    note: Note = Field(default="", description=_NOTE)
    section: Section | None = Field(
        default=None, description=f"{_SECTION} Left out, CEPI finds it for common items."
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.amount is None) != (self.unit is None):
            raise PydanticCustomError("amount_and_unit", "An amount needs a unit, and a unit one")
        return self


class ItemChange(BaseModel):
    """What to change in an item of the list; what is left out stays."""

    model_config = WRITE_CONFIG

    name: ItemName
    amounts: list[Amount] | None = Field(
        default=None,
        max_length=20,
        description="The whole amount to buy from now on, one entry per unit. An empty list: "
        "nobody says how much.",
    )
    note: Note | None = Field(default=None, description=f"{_NOTE} An empty text removes it.")
    section: Section | None = Field(default=None, description=_SECTION)

    @model_validator(mode="after")
    def _check(self) -> Self:
        units = [each.unit for each in self.amounts or []]
        if len(set(units)) < len(units):
            raise PydanticCustomError("unit_twice", "Give one amount per unit")
        return self


class SeenItemChange(ItemChange):
    """A change from a form that may have been open for a while."""

    seen: list[Amount] | None = Field(
        default=None,
        description="The amounts that the form started with. What others changed since is kept: "
        "only the difference between these and `amounts` is made.",
    )


class ListChanges(BaseModel):
    """Changes to some items; all others stay as they are."""

    model_config = WRITE_CONFIG

    add: list[NewItem] = Field(default=[], max_length=MAX_ITEMS)
    change: list[ItemChange] = Field(default=[], max_length=MAX_NAMED)
    tick: list[ItemName] = Field(default=[], max_length=MAX_NAMED)
    untick: list[ItemName] = Field(default=[], max_length=MAX_NAMED)
    remove: list[ItemName] = Field(default=[], max_length=MAX_NAMED)

    @model_validator(mode="after")
    def _check_names(self) -> Self:
        changed = [each.name for each in self.change]
        kept = {*changed, *self.tick, *self.untick, *(each.name for each in self.add)}
        if (
            len(set(changed)) < len(changed)
            or len(set(self.remove)) < len(self.remove)
            or kept & set(self.remove)
            or set(self.tick) & set(self.untick)
        ):
            raise PydanticCustomError("item_twice", "Say only one thing about each item")
        return self


class SeenListChanges(ListChanges):
    change: list[SeenItemChange] = Field(default=[], max_length=MAX_NAMED)


class RemovedItem(BaseModel):
    id: uuid.UUID
    name: str


class Changed(NamedTuple):
    added: list[str]
    changed: list[str]
    removed: list[RemovedItem]
    not_found: list[str]


def _open(db: Session, user_id: uuid.UUID) -> OpenList:
    """The list of the person's household, for a change. Until the transaction ends the person
    stays in it, and other changes to it wait."""
    return OpenList(db, hold_household_alone(db, user_id))


def _remember(
    db: Session, household_id: uuid.UUID, known: dict[str, ShoppingChoice], name: str, **what: str
) -> None:
    if name not in known:
        known[name] = ShoppingChoice(household_id=household_id, name=name)
        db.add(known[name])
    for field, value in what.items():
        setattr(known[name], field, value)


def _wanted_amounts(
    now: Amounts, wanted: Sequence[Amount], seen: Sequence[Amount] | None
) -> Amounts:
    """The exact amounts after a change to what people read, which is rounded. A unit that the
    person left as it was stays exactly as it is."""
    shown_now = shown_amounts(now)
    to = {each.unit: each.amount for each in wanted}
    before = shown_now if seen is None else {each.unit: each.amount for each in seen}
    result = dict(now)
    for unit in {*to, *before}:
        target, basis = to.get(unit, 0), before.get(unit, 0)
        if abs(target - basis) < 1e-6:
            continue
        others = shown_now.get(unit, 0) - basis
        result[unit] = target if abs(others) < 1e-6 else max(0, now.get(unit, 0) + target - basis)
    return result


def change_list(db: Session, user_id: uuid.UUID, changes: ListChanges) -> Changed:
    """Makes all the changes, except to items that aren't there (any more)."""
    shopping = _open(db, user_id)
    known = choices(db, shopping.household_id)
    done = Changed([], [], [], [])

    def missing(name: str) -> bool:
        if name in shopping.items:
            return False
        if name not in done.not_found:
            done.not_found.append(name)
        return True

    def changed(name: str) -> None:
        if name not in done.changed and name not in done.added:
            done.changed.append(name)

    for name in changes.remove:
        if not missing(name):
            done.removed.append(RemovedItem(id=shopping.items[name].id, name=name))
            shopping.remove(name)

    for new in changes.add:
        if new.name in shopping.items:
            changed(new.name)
        else:
            done.added.append(new.name)
        item = shopping.add(new.name, {new.unit: new.amount} if new.unit and new.amount else {})
        item.note = new.note or item.note
        if new.section:
            _remember(db, shopping.household_id, known, new.name, section=new.section)

    for change in changes.change:
        if missing(change.name):
            continue
        if change.amounts is not None:
            seen = change.seen if isinstance(change, SeenItemChange) else None
            now = shopping.amounts(change.name)
            shopping.set_amounts(change.name, _wanted_amounts(now, change.amounts, seen))
        if change.note is not None:
            shopping.items[change.name].note = change.note
        if change.section is not None:
            _remember(db, shopping.household_id, known, change.name, section=change.section)
        changed(change.name)

    for names, ticked in ((changes.tick, True), (changes.untick, False)):
        for name in names:
            if not missing(name):
                shopping.items[name].ticked = ticked
                changed(name)

    shopping.check_room()
    db.commit()
    return done


def restore_item(db: Session, user_id: uuid.UUID, item_id: uuid.UUID) -> None:
    """Undoes a removal, soon after it."""
    shopping = _open(db, user_id)
    shopping.bring_back(item_id)
    shopping.check_room()
    db.commit()


class Tick(BaseModel):
    """An item was put in the basket, or taken out of it, maybe a while ago."""

    model_config = WRITE_CONFIG

    id: uuid.UUID
    version: int = Field(description="The item's, when it was ticked.")
    ticked: bool


def tick_items(db: Session, user_id: uuid.UUID, ticks: Iterable[Tick]) -> None:
    """Ticks can arrive late. One for an item that went, or that is on a list the person has left,
    does nothing, and neither does one from before more of the item was needed."""
    items = {item.id: item for item in _open(db, user_id).items.values()}
    for tick in ticks:
        item = items.get(tick.id)
        if item is not None and (item.version == tick.version or not tick.ticked):
            item.ticked = tick.ticked
    db.commit()


# --- what recipes need ----------------------------------------------------------------------------


class Pick(BaseModel):
    """One line of what is needed, as it was shown."""

    model_config = WRITE_CONFIG

    name: ItemName
    optional: bool = False


class Picks(BaseModel):
    """What the member chose. What isn't named is put on the list unless it is in stock or
    optional."""

    model_config = WRITE_CONFIG

    take: list[Pick] = Field(default=[], max_length=MAX_NAMED)
    leave: list[Pick] = Field(default=[], max_length=MAX_NAMED)


class Need(BaseModel):
    """An item that meals or a recipe need."""

    name: str
    amounts: list[Amount] = Field(description="Empty when the recipes don't say how much.")
    optional: bool = Field(description="The recipes can do without.")
    in_stock: bool = Field(description="The pantry has it, but doesn't know how much.")
    meals: list[str] = Field(description="The titles of what needs it.")


Needs = dict[NeedKey, float]


def _needs_of(recipe: Recipe, servings: int) -> Needs:
    """What cooking so many servings takes. A range counts with its upper number."""
    needs: Needs = {}
    for line in recipe.ingredients:
        key = NeedKey(item_name(line.item), line.unit or "", line.optional)
        if line.amount is None:
            needs[key] = 1
        else:
            amount = (line.amount_max or line.amount) * servings / recipe.servings
            needs[key] = needs.get(key, 0) + amount
    return {key: round(amount, 6) for key, amount in needs.items()}


def _describe_needs(all_needs: Iterable[tuple[str, Needs]], pantry: dict[str, str]) -> list[Need]:
    amounts: dict[tuple[str, bool], Amounts] = {}
    titles: dict[tuple[str, bool], dict[str, None]] = {}
    for title, needs in all_needs:
        for key, amount in needs.items():
            line = key.name, key.optional
            amounts[line] = add_up(amounts.get(line, {}), {key.unit: amount})
            titles.setdefault(line, {})[title] = None
    return [
        Need(
            name=name,
            amounts=_list(amounts[name, optional]),
            optional=optional,
            in_stock=pantry.get(name) == "in stock",
            meals=list(titles[name, optional]),
        )
        for name, optional in sorted(amounts)
    ]


def _left_out(needs: Needs, pantry: dict[str, str], picks: Picks | None = None) -> set[NeedKey]:
    take = {(pick.name, pick.optional) for pick in picks.take} if picks else set()
    leave = {(pick.name, pick.optional) for pick in picks.leave} if picks else set()
    return {
        key
        for key in needs
        if (key.name, key.optional) in leave
        or (
            (key.name, key.optional) not in take
            and (key.optional or pantry.get(key.name) == "in stock")
        )
    }


# --- from a recipe --------------------------------------------------------------------------------


def _readable(db: Session, user: User, recipe_id: uuid.UUID) -> Recipe:
    recipe = db.scalar(
        select(Recipe)
        .where(Recipe.id == recipe_id, can_read(user))
        .options(selectinload(Recipe.ingredients))
    )
    if recipe is None:
        raise RecipeNotFound
    return recipe


def recipe_needs(db: Session, user: User, recipe_id: uuid.UUID, servings: int) -> list[Need]:
    recipe = _readable(db, user, recipe_id)
    pantry = _pantry_states(db, _household_id(db, user.id))
    return _describe_needs([(recipe.title, _needs_of(recipe, servings))], pantry)


def add_recipe(db: Session, user: User, recipe_id: uuid.UUID, servings: int, picks: Picks) -> None:
    """Adds what the recipe needs as if it was added by hand: the list doesn't follow it."""
    shopping = _open(db, user.id)
    needs = _needs_of(_readable(db, user, recipe_id), servings)
    left_out = _left_out(needs, _pantry_states(db, shopping.household_id), picks)
    for key, amount in needs.items():
        if key not in left_out:
            shopping.add(key.name, {key.unit: amount} if key.unit else {})
    shopping.check_room()
    db.commit()


# --- from the plan --------------------------------------------------------------------------------


class ItemAmounts(BaseModel):
    name: str
    amounts: list[Amount]


def _item_amounts(items: Mapping[str, Amounts]) -> list[ItemAmounts]:
    return [ItemAmounts(name=name, amounts=_list(amounts)) for name, amounts in items.items()]


class MealName(BaseModel):
    day: date
    title: str


class UnknownMeal(MealName):
    recipe_unavailable: bool = Field(
        description="It was planned from a recipe that is gone or that the user can't read; "
        "otherwise it is only a text."
    )


class PlanNeeds(BaseModel):
    """What the meals of some days need that the list doesn't cover yet. Leftovers need nothing."""

    meals: list[MealName] = Field(description="The meals that need it.")
    needs: list[Need]
    covered: list[MealName] = Field(description="Meals that the list covers already.")
    unknown: list[UnknownMeal] = Field(description="Meals whose ingredients aren't known.")


def _planned(household_id: uuid.UUID, user: User):
    """Meals of the plan, each with its recipe if this person can read it. The caller says which."""
    return (
        select(PlannedMeal, Recipe)
        .outerjoin(Recipe, and_(Recipe.id == PlannedMeal.recipe_id, can_read(user)))
        .where(PlannedMeal.household_id == household_id, PlannedMeal.removed_at.is_(None))
        .order_by(PlannedMeal.day, PlannedMeal.created_at, PlannedMeal.id)
        .options(selectinload(Recipe.ingredients))
    )


class NewMeal(NamedTuple):
    id: uuid.UUID
    day: date
    title: str
    needs: Needs


class DayMeals(NamedTuple):
    """The meals of some days that aren't leftovers."""

    new: list[NewMeal]
    covered: list[MealName]
    unknown: list[UnknownMeal]


def _day_meals(db: Session, user: User, household_id: uuid.UUID, days: Iterable[date]) -> DayMeals:
    rows = db.execute(_planned(household_id, user).where(PlannedMeal.day.in_(set(days)))).all()
    ids = [meal.id for meal, _ in rows]
    covered = set(db.scalars(select(ShoppingMeal.meal_id).where(ShoppingMeal.meal_id.in_(ids))))
    found = DayMeals([], [], [])
    for meal, recipe in rows:
        name = {"day": meal.day, "title": recipe.title if recipe else meal.title}
        if meal.leftovers:
            continue
        if recipe is None:
            found.unknown.append(UnknownMeal(**name, recipe_unavailable=meal.from_recipe))
        elif meal.id in covered:
            found.covered.append(MealName(**name))
        else:
            needs = _needs_of(recipe, meal.servings)
            found.new.append(NewMeal(meal.id, meal.day, recipe.title, needs))
    return found


def plan_needs(db: Session, user: User, days: Iterable[date]) -> PlanNeeds:
    household_id = _household_id(db, user.id)
    found = _day_meals(db, user, household_id, days)
    return PlanNeeds(
        meals=[MealName(day=meal.day, title=meal.title) for meal in found.new],
        needs=_describe_needs(
            [(meal.title, meal.needs) for meal in found.new], _pantry_states(db, household_id)
        ),
        covered=found.covered,
        unknown=found.unknown,
    )


class AddedDays(NamedTuple):
    meals: DayMeals
    added: list[ItemAmounts]
    left_out: list[ItemAmounts]


def add_planned_days(db: Session, user: User, days: Iterable[date], picks: Picks) -> AddedDays:
    """Adds what the meals of these days need, except of those that the list covers already."""
    shopping = _open(db, user.id)
    found = _day_meals(db, user, shopping.household_id, days)
    pantry = _pantry_states(db, shopping.household_id)
    added: dict[str, Amounts] = {}
    left_out: dict[str, Amounts] = {}
    for meal in found.new:
        covering = ShoppingMeal(
            meal_id=meal.id, household_id=shopping.household_id, day=meal.day, title=meal.title
        )
        db.add(covering)
        did = shopping.follow(covering, meal.needs, _left_out(meal.needs, pantry, picks))
        for total, items in ((added, did.more), (left_out, did.left_out)):
            for name, amounts in items.items():
                total[name] = add_up(total.get(name, {}), amounts)
    shopping.check_room()
    db.commit()
    return AddedDays(found, _item_amounts(added), _item_amounts(left_out))


class PlanChange(BaseModel):
    """A meal that the list covers and that isn't any more what the list knows, with what following
    it does to the list."""

    meal_id: uuid.UUID
    day: date
    title: str
    change: Literal["changed", "moved", "removed"]
    more: list[ItemAmounts] = Field(description="What is put on the list.")
    less: list[ItemAmounts] = Field(description="What is taken off the list.")
    left_out: list[ItemAmounts] = Field(
        description="What it needs more of but the list leaves out, because it is at home or "
        "optional."
    )


def _differ(meal: ShoppingMeal, needs: Needs) -> bool:
    before = {NeedKey(each.name, each.unit, each.optional): each.needed for each in meal.needs}
    return any(abs(before.get(key, 0) - needs.get(key, 0)) >= 1e-3 for key in {*before, *needs})


def _follow_plan(db: Session, user: User, shopping: OpenList, today: date) -> list[PlanChange]:
    """Brings the covered meals from `today` on up to date; what is over doesn't matter any more."""
    planned = {
        meal.id: (meal, recipe)
        for meal, recipe in db.execute(
            _planned(shopping.household_id, user).where(
                PlannedMeal.id.in_(
                    select(ShoppingMeal.meal_id).where(
                        ShoppingMeal.household_id == shopping.household_id
                    )
                ),
                or_(
                    PlannedMeal.day >= today,
                    PlannedMeal.id.in_(
                        select(ShoppingMeal.meal_id).where(ShoppingMeal.day >= today)
                    ),
                ),
            )
        )
    }
    covered = db.scalars(
        select(ShoppingMeal)
        .where(
            ShoppingMeal.household_id == shopping.household_id,
            or_(ShoppingMeal.day >= today, ShoppingMeal.meal_id.in_(planned)),
        )
        .options(selectinload(ShoppingMeal.needs))
        .order_by(ShoppingMeal.day, ShoppingMeal.meal_id)
        .execution_options(populate_existing=True)
    ).all()
    pantry = _pantry_states(db, shopping.household_id)
    changes = []
    for covering in covered:
        meal, recipe = planned.get(covering.meal_id, (None, None))
        needs: Needs | None = {}
        if meal is not None and recipe is not None and not meal.leftovers:
            needs = _needs_of(recipe, meal.servings)
        elif meal is not None and meal.from_recipe and not meal.leftovers:
            needs = None  # nobody knows; what is on the list stays
        if meal is None:
            change = "removed"
        elif needs is not None and _differ(covering, needs):
            change = "changed"
        elif meal.day != covering.day:
            change = "moved"
        else:
            continue
        did = Followed({}, {}, {})
        if needs is not None:
            did = shopping.follow(covering, needs, _left_out(needs, pantry))
        if meal is None:
            db.delete(covering)
        else:
            covering.day = meal.day
            covering.title = recipe.title if recipe else meal.title
        changes.append(
            PlanChange(
                meal_id=covering.meal_id,
                day=covering.day,
                title=covering.title,
                change=change,
                more=_item_amounts(did.more),
                less=_item_amounts(did.less),
                left_out=_item_amounts(did.left_out),
            )
        )
    return changes


def plan_changes(db: Session, user: User, today: date) -> list[PlanChange]:
    """What changed in the plan since the list last followed it, from `today` on."""
    # Works out what following would do, and takes it back.
    with db.no_autoflush:
        changes = _follow_plan(db, user, OpenList(db, _household_id(db, user.id)), today)
    db.rollback()
    return changes


def follow_plan(db: Session, user: User, today: date) -> list[PlanChange]:
    """Brings the list up to date with the plan, from `today` on; says what that did."""
    shopping = _open(db, user.id)
    changes = _follow_plan(db, user, shopping, today)
    shopping.check_room()
    db.commit()
    return changes


# --- bought ---------------------------------------------------------------------------------------


class Finished(NamedTuple):
    in_pantry: list[str]
    not_in_pantry: list[str]


def _finish(db: Session, shopping: OpenList, bought: Mapping[str, BoughtPlace | None]) -> Finished:
    """Takes these items off the list and puts them in stock in the pantry. What the pantry doesn't
    have yet goes to the given place, which the household keeps, or to the one from the last
    time."""
    household_id = shopping.household_id
    pantry = _pantry_states(db, household_id)
    known = choices(db, household_id)
    places: dict[str, BoughtPlace | None] = {}
    for name, place in bought.items():
        if name in pantry:
            places[name] = None
            continue
        if place is not None:
            _remember(db, household_id, known, name, place=place)
        places[name] = known[name].place if name in known else None
    if unclear := sorted(name for name in places if name not in pantry and not places[name]):
        raise ListError(
            "Nothing was changed. The pantry doesn't have these yet: "
            f"{', '.join(unclear)}. Say for each where it goes (fridge, freezer or cupboard), or "
            "'none' to keep it out of the pantry."
        )
    kept_out = [name for name in places if places[name] == "none"]
    stocked = {name: place for name, place in places.items() if place != "none"}
    for name in bought:
        shopping.take_off(name)
    put_in_stock(db, household_id, stocked)
    db.commit()
    return Finished(in_pantry=list(stocked), not_in_pantry=kept_out)


class BoughtItem(BaseModel):
    model_config = WRITE_CONFIG

    id: uuid.UUID
    place: BoughtPlace | None = Field(
        default=None, description="Needed for an item that is new to the pantry."
    )


def finish_ticked(db: Session, user_id: uuid.UUID, bought: Iterable[BoughtItem]) -> Finished:
    """For the page: of the items that the member saw, those that are (still) ticked."""
    shopping = _open(db, user_id)
    places = {each.id: each.place for each in bought}
    ticked = {
        name: places[item.id]
        for name, item in shopping.items.items()
        if item.ticked and item.id in places
    }
    return _finish(db, shopping, ticked)


def finish_named(
    db: Session,
    user_id: uuid.UUID,
    names: Iterable[str] | None,
    places: Mapping[str, BoughtPlace],
) -> tuple[Finished, list[str]]:
    """For Claude: the items with these names, ticked or not, or everything that is ticked. Also
    returns the names that aren't on the list."""
    shopping = _open(db, user_id)
    if names is None:
        names = [name for name, item in shopping.items.items() if item.ticked]
    names = list(dict.fromkeys(names))
    bought = {name: places.get(name) for name in names if name in shopping.items}
    return _finish(db, shopping, bought), [name for name in names if name not in bought]


# --- routes ---------------------------------------------------------------------------------------


class ShoppingList(BaseModel):
    items: list[ListItem] = Field(description="All of them, by section and name.")


class ChangedShoppingList(ShoppingList):
    """The list after a change."""

    removed: list[RemovedItem] = Field(description="They can be restored for a while.")
    not_found: list[str] = Field(description="Items to change or remove that aren't there.")


class Ticks(BaseModel):
    model_config = WRITE_CONFIG

    ticks: list[Tick] = Field(max_length=MAX_NAMED)


class PlannedDays(Picks):
    days: list[Day] = Field(min_length=1, max_length=MAX_DAYS)


class CookedRecipe(Picks):
    servings: ServingsToCook


class Today(BaseModel):
    model_config = WRITE_CONFIG

    today: Day = Field(description="The calendar date where the user is.")


class Bought(BaseModel):
    model_config = WRITE_CONFIG

    items: list[BoughtItem] = Field(min_length=1, max_length=MAX_NAMED)


def _whole(db: Session, user: User) -> ShoppingList:
    return ShoppingList(items=read_list(db, user.id))


@router.get("")
def get_list(user: CurrentUser, db: DbSession) -> ShoppingList:
    return _whole(db, user)


@router.patch("")
def patch_list(changes: SeenListChanges, user: CurrentUser, db: DbSession) -> ChangedShoppingList:
    done = change_list(db, user.id, changes)
    return ChangedShoppingList(
        items=read_list(db, user.id), removed=done.removed, not_found=done.not_found
    )


@router.post("/removed/{item_id}/restore")
def restore(item_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ShoppingList:
    restore_item(db, user.id, item_id)
    return _whole(db, user)


@router.post("/ticks")
def post_ticks(ticks: Ticks, user: CurrentUser, db: DbSession) -> ShoppingList:
    tick_items(db, user.id, ticks.ticks)
    return _whole(db, user)


@router.post("/finish")
def finish(bought: Bought, user: CurrentUser, db: DbSession) -> ShoppingList:
    """Done shopping. Items that were unticked or went in the meantime are left alone."""
    finish_ticked(db, user.id, bought.items)
    return _whole(db, user)


@router.get("/planned")
def get_plan_needs(
    day: Annotated[list[Day], Query(min_length=1, max_length=MAX_DAYS)],
    user: CurrentUser,
    db: DbSession,
) -> PlanNeeds:
    return plan_needs(db, user, day)


@router.post("/planned")
def add_days(planned: PlannedDays, user: CurrentUser, db: DbSession) -> ShoppingList:
    add_planned_days(db, user, planned.days, planned)
    return _whole(db, user)


@router.get("/plan-changes")
def get_plan_changes(today: Day, user: CurrentUser, db: DbSession) -> list[PlanChange]:
    return plan_changes(db, user, today)


@router.post("/plan-changes")
def follow(body: Today, user: CurrentUser, db: DbSession) -> ShoppingList:
    follow_plan(db, user, body.today)
    return _whole(db, user)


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
) -> ShoppingList:
    add_recipe(db, user, recipe_id, cooked.servings, cooked)
    return _whole(db, user)


@router.get("/suggestions")
def suggest_names(user: CurrentUser, db: DbSession) -> list[str]:
    """Names to suggest for an item: those in the household's recipes, in its pantry, and of items
    it made a choice about."""
    in_recipes = (
        select(RecipeIngredient.item)
        .join(Recipe, Recipe.id == RecipeIngredient.recipe_id)
        .where(is_in_household(user.id))
    )
    household_id = select(User.household_id).where(User.id == user.id).scalar_subquery()
    in_pantry = select(PantryItem.name).where(PantryItem.household_id == household_id)
    chosen = select(ShoppingChoice.name).where(ShoppingChoice.household_id == household_id)
    return sorted(db.scalars(in_recipes.union(in_pantry, chosen)))
