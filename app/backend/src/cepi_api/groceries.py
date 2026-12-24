"""The household's groceries: what it has to buy and what it usually has, for every member to read
and change.

An item goes by its name and is there once. Ticked off, it stays for a few hours to undo that, and
then it is gone: CEPI doesn't know what is at home. That it was ticked off is kept
(`BoughtItem`); nothing reads that yet. What is usual is a list of names next to that,
which only `usual` and `not_usual` change. The API's routes and the MCP's
tools call the same functions, and every change goes through `Groceries`. What recipes
need is in `grocery_needs`. See docs/plans/simplify.md.
"""

import math
import unicodedata
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Annotated, NamedTuple, Self

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.households import hold_household_alone
from cepi_api.ingredients import UNITS, WRITE_CONFIG, Name, Storable, Unit
from cepi_api.language import DEFAULT_LANGUAGE, LANGUAGES, plain
from cepi_api.models import (
    BoughtItem,
    Grocery,
    ItemSection,
    LeftOutItem,
    Recipe,
    RecipeIngredient,
    User,
    UsualItem,
)
from cepi_api.recipes import can_read
from cepi_api.refusals import Refusal
from cepi_api.sections import SECTIONS, Section, section_of

router = APIRouter(prefix="/api/groceries")

DbSession = Annotated[Session, Depends(get_session)]

# Together these keep all of them below what Claude Code takes from a tool (25,000 tokens).
MAX_ITEMS = 300
MAX_NOTE = 100
# How long what was ticked off is still shown, so that a wrong tick can be taken back.
JUST_BOUGHT = timedelta(hours=3)
# How long a removed item can be brought back, at least.
KEEP_REMOVED = timedelta(hours=1)

# How much of something, by unit.
Amounts = dict[str, float]


class GroceriesError(Refusal):
    """This change to the groceries isn't possible, and nothing was changed."""


def item_name(name: str) -> str:
    """However it was typed, the same name is the same item."""
    return " ".join(unicodedata.normalize("NFC", name).lower().split())


ItemName = Annotated[Name, AfterValidator(item_name)]
Note = Annotated[str, Field(max_length=MAX_NOTE), Storable]


# --- amounts --------------------------------------------------------------------------------------

_READABLE = (0, 1 / 8, 1 / 6, 1 / 4, 1 / 3, 3 / 8, 1 / 2, 5 / 8, 2 / 3, 3 / 4, 5 / 6, 7 / 8, 1)


def shown(amount: float, unit: str) -> float:
    """The amount as people read it, rounded up so that enough is bought: whole grams and
    millilitres, simple fractions for the rest."""
    if unit in ("g", "ml"):
        return max(1, math.ceil(amount - 0.01))
    whole = math.floor(amount)
    for fraction in _READABLE:
        if abs(amount - whole - fraction) < 0.002 and whole + fraction > 0:
            return round(whole + fraction, 3)
    return math.ceil(amount * 4) / 4


def shown_amounts(amounts: Mapping[str, float]) -> Amounts:
    """In a fixed order."""
    return {unit: shown(amounts[unit], unit) for unit in UNITS if amounts.get(unit, 0) > 1e-6}


def add_up(*several: Mapping[str, float]) -> Amounts:
    total: defaultdict[str, float] = defaultdict(float)
    for amounts in several:
        for unit, amount in amounts.items():
            total[unit] += amount
    return dict(total)


# --- the items, and what can happen to them -------------------------------------------------------


class Groceries:
    """A household's items by name, for a change. Until the transaction ends the person stays in
    the household, and other changes to its things wait. The caller ends with `save`."""

    def __init__(self, db: Session, user_id: uuid.UUID) -> None:
        self.db = db
        self.household_id = hold_household_alone(db, user_id)
        self.now = datetime.now(UTC)
        db.execute(
            delete(Grocery).where(
                Grocery.household_id == self.household_id,
                Grocery.bought_at <= self.now - JUST_BOUGHT,
            )
        )
        rows = db.scalars(
            select(Grocery)
            .where(Grocery.household_id == self.household_id, Grocery.removed_at.is_(None))
            .execution_options(populate_existing=True)
        )
        self.items = {item.name: item for item in rows}
        self._at_first = len(self.items)
        usual = db.scalars(
            select(UsualItem)
            .where(UsualItem.household_id == self.household_id)
            .execution_options(populate_existing=True)
        )
        self.usual = {each.name: each for each in usual}

    def save(self) -> None:
        # There can be more from before there was one limit for everything; then no more fit.
        if len(self.items) > max(MAX_ITEMS, self._at_first):
            raise GroceriesError(
                "too_many_items",
                f"The groceries can have at most {MAX_ITEMS} items. "
                "Nothing was changed; remove some first.",
                max=MAX_ITEMS,
            )
        self.db.commit()

    def _item(self, name: str) -> Grocery:
        item = self.items.get(name)
        if item is None:
            item = Grocery(
                id=uuid.uuid4(),
                household_id=self.household_id,
                name=name,
                to_buy=True,
                amounts={},
                note="",
                version=0,
            )
            self.db.add(item)
            self.items[name] = item
        return item

    def need(self, name: str, amounts: Mapping[str, float]) -> Grocery:
        """It has to be bought, or more of it: nobody has all of that in the basket yet."""
        item = self._item(name)
        # Ticked off it has no amounts, so this is all there is to buy.
        item.amounts = add_up(item.amounts, amounts)
        item.to_buy = True
        item.bought = item.bought_at = None
        item.version += 1
        return item

    def tick_off(self, item: Grocery) -> None:
        """It was bought, or it is at home already."""
        if item.to_buy:
            item.bought, item.bought_at = item.amounts, self.now
            item.to_buy, item.amounts = False, {}
            self.db.add(
                BoughtItem(
                    household_id=self.household_id,
                    name=item.name,
                    bought_at=self.now,
                    amounts=item.bought,
                )
            )
            # One change can tick, untick and tick again.
            self.db.flush()

    def put_back(self, item: Grocery) -> None:
        """It wasn't ticked off rightly: it is to buy as it was."""
        if item.bought is not None:
            self.db.execute(
                delete(BoughtItem).where(
                    BoughtItem.household_id == self.household_id,
                    BoughtItem.name == item.name,
                    BoughtItem.bought_at == item.bought_at,
                )
            )
            item.to_buy, item.amounts = True, item.bought
            item.bought = item.bought_at = None

    def set_amounts(self, name: str, wanted: Mapping[str, float]) -> None:
        """Makes the whole amount to buy this."""
        item = self._item(name)
        wanted = {unit: amount for unit, amount in wanted.items() if amount > 1e-6}
        if any(amount - item.amounts.get(unit, 0) > 1e-6 for unit, amount in wanted.items()):
            item.amounts = {}
            self.need(name, wanted)
        else:
            item.amounts = wanted

    def remove(self, name: str) -> None:
        """Takes it out, so that `bring_back` can undo that for a while."""
        self.db.execute(
            delete(Grocery).where(
                Grocery.household_id == self.household_id,
                Grocery.removed_at < self.now - KEEP_REMOVED,
            )
        )
        self.items.pop(name).removed_at = self.now

    def choose_section(self, name: str, section: Section) -> None:
        """Remembers where the shop has it, also for when the item is gone and needed again."""
        chosen = self.db.get(ItemSection, (self.household_id, name), populate_existing=True)
        # CEPI finds that itself, for every member. Only "other" is worth remembering: it isn't a
        # guess any more.
        found = {section_of(name, language) for language in LANGUAGES}
        if found == {section} and section != "other":
            if chosen is not None:
                self.db.delete(chosen)
        elif chosen is not None:
            chosen.section = section
        else:
            self.db.add(ItemSection(household_id=self.household_id, name=name, section=section))
        # The same item can be named twice in one change.
        self.db.flush()

    def make_usual(self, name: str) -> None:
        if name not in self.usual:
            self.usual[name] = UsualItem(household_id=self.household_id, name=name)
            self.db.add(self.usual[name])

    def make_not_usual(self, name: str) -> None:
        self.db.delete(self.usual.pop(name))

    def bring_back(self, item_id: uuid.UUID) -> None:
        """Undoes a removal. If the item was added again since and both are to buy, they add up."""
        removed = self.db.scalar(
            select(Grocery)
            .where(Grocery.id == item_id, Grocery.household_id == self.household_id)
            .execution_options(populate_existing=True)
        )
        if removed is None:
            raise GroceriesError(
                "item_is_gone", "This item can't be brought back any more. Add it again."
            )
        if removed.removed_at is None:
            return  # someone was faster
        if (item := self.items.get(removed.name)) is None:
            removed.removed_at = None
            self.items[removed.name] = removed
            return
        if removed.to_buy:
            self.need(removed.name, removed.amounts)
        item.note = item.note or removed.note
        self.db.delete(removed)


# --- reading --------------------------------------------------------------------------------------


_KNOWN = 'False when it is in "other" only because CEPI doesn\'t know the item: worth asking.'


class Amount(BaseModel):
    model_config = WRITE_CONFIG

    amount: float = Field(strict=True, ge=0.001, le=1_000_000)
    unit: Unit = Field(description="Convert kg to g, and l to ml. Things you count are 'piece'.")


class Item(BaseModel):
    id: uuid.UUID
    name: str
    to_buy: bool = Field(description="Otherwise it was ticked off a short while ago.")
    amounts: list[Amount] = Field(
        description="How much to buy. They stand next to each other: units aren't converted. Empty "
        "when nobody said how much, and for what was ticked off."
    )
    bought: list[Amount] | None = Field(
        description="For what was ticked off, `amounts` as they were: that can still be taken "
        "back. Null for what is to buy."
    )
    note: str = Field(description="Empty when there is none.")
    section: Section
    section_known: bool = Field(description=_KNOWN)
    version: int = Field(description="Goes up when more is needed; a tick names it.")


class Usual(BaseModel):
    """An item the household always wants to have, whether or not it is in `items`."""

    name: str
    section: Section
    section_known: bool = Field(description=_KNOWN)


def by_name(name: str) -> tuple[str, str]:
    """To sort by: "češnjak" comes with the C, not after the Z."""
    return plain(name), name


def as_list(amounts: Mapping[str, float]) -> list[Amount]:
    return [Amount(amount=n, unit=unit) for unit, n in shown_amounts(amounts).items()]


def household_items(user_id: uuid.UUID):
    """The items of the household this person is in now."""
    return (
        select(Grocery)
        .join(User, User.household_id == Grocery.household_id)
        .where(
            User.id == user_id,
            Grocery.removed_at.is_(None),
            Grocery.to_buy | (Grocery.bought_at > datetime.now(UTC) - JUST_BOUGHT),
        )
    )


def _find_sections(db: Session, user_id: uuid.UUID) -> Callable[[str], dict]:
    """Says of a name where the shop has it: where the household chose, or else where CEPI thinks,
    if it knows. That can depend on the person's language ("paprika")."""
    language = db.scalar(select(User.language).where(User.id == user_id)) or DEFAULT_LANGUAGE
    rows = db.execute(
        select(ItemSection.name, ItemSection.section)
        .join(User, User.household_id == ItemSection.household_id)
        .where(User.id == user_id)
    )
    chosen = {name: section for name, section in rows}

    def find(name: str) -> dict:
        section = chosen.get(name) or section_of(name, language)
        return {"section": section, "section_known": name in chosen or section != "other"}

    return find


def read_groceries(db: Session, user_id: uuid.UUID) -> list[Item]:
    """What the person's household has to buy and has just ticked off, by section and name."""
    where = _find_sections(db, user_id)
    rows = db.scalars(household_items(user_id).execution_options(populate_existing=True))
    items = [
        Item(
            id=row.id,
            name=row.name,
            to_buy=row.to_buy,
            amounts=as_list(row.amounts),
            bought=None if row.bought is None else as_list(row.bought),
            note=row.note,
            **where(row.name),
            version=row.version,
        )
        for row in rows
    ]
    return sorted(items, key=lambda item: (SECTIONS.index(item.section), by_name(item.name)))


def read_usual(db: Session, user_id: uuid.UUID) -> list[Usual]:
    """What the person's household usually has, by section and name."""
    where = _find_sections(db, user_id)
    names = db.scalars(
        select(UsualItem.name)
        .join(User, User.household_id == UsualItem.household_id)
        .where(User.id == user_id)
    )
    usual = [Usual(name=name, **where(name)) for name in names]
    return sorted(usual, key=lambda each: (SECTIONS.index(each.section), by_name(each.name)))


def read_left_out(db: Session, user_id: uuid.UUID) -> list[str]:
    """What the person's household left out when it last added a recipe that needs it."""
    return list(
        db.scalars(
            select(LeftOutItem.name)
            .join(User, User.household_id == LeftOutItem.household_id)
            .where(User.id == user_id)
            .order_by(LeftOutItem.name)
        )
    )


# --- changing -------------------------------------------------------------------------------------

_NAME = (
    "What to buy, as a lowercase singular name without amount, size, brand or preparation, like an "
    "`item` in recipes. If it is there already, use that name, also when it is in another "
    "language: amounts add up by it."
)
_NOTE = "Anything short worth knowing, such as a brand to buy."
_SECTION = (
    "Where the shop has it, only to correct where it is now or when CEPI wouldn't know the item. "
    "It is remembered for this name."
)


class ToBuy(BaseModel):
    """An item to buy: a new one, or more of one that is to buy already."""

    model_config = WRITE_CONFIG

    name: ItemName = Field(description=_NAME, examples=["egg", "dish soap", "crveni luk"])
    note: Note | None = Field(default=None, description=f"{_NOTE} An empty text removes it.")
    section: Section | None = Field(default=None, description=_SECTION)
    amount: float | None = Field(
        default=None,
        strict=True,
        ge=0.001,
        le=1_000_000,
        description="Added to what is to buy of the item already. Leave it out when nobody said "
        "how much.",
    )
    unit: Unit | None = Field(
        default=None,
        description="Present exactly when `amount` is. " + Amount.model_fields["unit"].description,
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        if (self.amount is None) != (self.unit is None):
            raise PydanticCustomError("amount_and_unit", "An amount needs a unit, and a unit one")
        return self


class ItemChange(BaseModel):
    """What to correct in an item that is there; what is left out stays."""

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


class GroceryChanges(BaseModel):
    """Changes to some items; all others stay as they are."""

    model_config = WRITE_CONFIG

    to_buy: list[ToBuy] = Field(default=[], max_length=MAX_ITEMS)
    change: list[ItemChange] = Field(default=[], max_length=MAX_ITEMS)
    bought: list[ItemName] = Field(default=[], max_length=MAX_ITEMS)
    remove: list[ItemName] = Field(default=[], max_length=MAX_ITEMS)
    # Apart from the others: an item can become usual and be to buy in one go. There can be any
    # number of usual items, only not in one change.
    usual: list[ItemName] = Field(default=[], max_length=MAX_ITEMS)
    not_usual: list[ItemName] = Field(default=[], max_length=MAX_ITEMS)

    @model_validator(mode="after")
    def _check_names(self) -> Self:
        # The same item can be needed twice, for two dishes; anything else is said once.
        said = [*{each.name for each in self.to_buy}, *(each.name for each in self.change)]
        said += [*self.bought, *self.remove]
        usual = [*self.usual, *self.not_usual]
        if len(set(said)) < len(said) or len(set(usual)) < len(usual):
            raise PydanticCustomError("item_twice", "Say only one thing about each item")
        return self


class SeenGroceryChanges(GroceryChanges):
    change: list[SeenItemChange] = Field(default=[], max_length=MAX_ITEMS)


class RemovedItem(BaseModel):
    id: uuid.UUID
    name: str


class Changed(NamedTuple):
    added: list[str]
    changed: list[str]
    bought: list[str]
    removed: list[RemovedItem]
    not_found: list[str]
    usual: list[str]
    not_usual: list[str]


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


def change_groceries(db: Session, user_id: uuid.UUID, changes: GroceryChanges) -> Changed:
    groceries = Groceries(db, user_id)
    done = make_changes(groceries, changes)
    groceries.save()
    return done


def make_changes(groceries: Groceries, changes: GroceryChanges) -> Changed:
    """Makes all the changes, except to items to change, tick off or remove, or to take off what
    is usual, that aren't there (any more). The caller saves."""
    items = groceries.items
    before = set(items)
    done = Changed([], [], [], [], [], [], [])

    for name in changes.bought:
        if name in items:
            groceries.tick_off(items[name])
            done.bought.append(name)
        else:
            done.not_found.append(name)

    for name in changes.remove:
        if name in items:
            done.removed.append(RemovedItem(id=items[name].id, name=name))
            groceries.remove(name)
        else:
            done.not_found.append(name)

    for new in changes.to_buy:
        amounts = {new.unit: new.amount} if new.unit and new.amount else {}
        _describe(groceries, groceries.need(new.name, amounts), new)
    for name in dict.fromkeys(each.name for each in changes.to_buy):
        (done.changed if name in before else done.added).append(name)

    for change in changes.change:
        if (item := items.get(change.name)) is None:
            # What is only usual has nothing else to change.
            only_section = change.amounts is None and change.note is None
            if change.name in groceries.usual and change.section and only_section:
                groceries.choose_section(change.name, change.section)
                done.changed.append(change.name)
            else:
                done.not_found.append(change.name)
            continue
        if change.amounts is not None:
            seen = change.seen if isinstance(change, SeenItemChange) else None
            wanted = _wanted_amounts(item.amounts, change.amounts, seen)
            groceries.set_amounts(change.name, wanted)
        _describe(groceries, item, change)
        done.changed.append(change.name)

    for name in changes.usual:
        groceries.make_usual(name)
        done.usual.append(name)
    for name in changes.not_usual:
        if name in groceries.usual:
            groceries.make_not_usual(name)
            done.not_usual.append(name)
        elif name not in done.not_found:
            done.not_found.append(name)
    return done


def _describe(groceries: Groceries, item: Grocery, said: ToBuy | ItemChange) -> None:
    if said.note is not None:
        item.note = said.note
    if said.section is not None:
        groceries.choose_section(item.name, said.section)


def restore_item(db: Session, user_id: uuid.UUID, item_id: uuid.UUID) -> None:
    """Undoes a removal, soon after it."""
    groceries = Groceries(db, user_id)
    groceries.bring_back(item_id)
    groceries.save()


class Tick(BaseModel):
    """An item was ticked off, or not after all, maybe a while ago."""

    model_config = WRITE_CONFIG

    id: uuid.UUID
    version: int = Field(description="The item's, when it was ticked or unticked.")
    ticked: bool


def tick_items(db: Session, user_id: uuid.UUID, ticks: Iterable[Tick]) -> None:
    """Ticks can arrive late, and twice. One for an item that went, or that belongs to a household
    the person has left, does nothing, and neither does one from before more was needed."""
    groceries = Groceries(db, user_id)
    items = {item.id: item for item in groceries.items.values()}
    for tick in ticks:
        item = items.get(tick.id)
        if item is None or item.version != tick.version:
            continue
        if tick.ticked:
            groceries.tick_off(item)
        else:
            groceries.put_back(item)
    groceries.save()


# --- routes ---------------------------------------------------------------------------------------


class AllGroceries(BaseModel):
    items: list[Item] = Field(description="All of them, by section and name.")
    usual: list[Usual] = Field(
        description="What the household always wants to have, by section and name."
    )


class ChangedGroceries(AllGroceries):
    """The groceries after a change."""

    removed: list[RemovedItem] = Field(description="They can be restored for a while.")
    not_found: list[str] = Field(
        description="Items to change, tick off, remove or take off what is usual that aren't there."
    )


class Ticks(BaseModel):
    model_config = WRITE_CONFIG

    # More than there can be items: some may be for items that are gone.
    ticks: list[Tick] = Field(max_length=3 * MAX_ITEMS)


def everything(db: Session, user: User) -> AllGroceries:
    return AllGroceries(items=read_groceries(db, user.id), usual=read_usual(db, user.id))


@router.get("")
def get_groceries(user: CurrentUser, db: DbSession) -> AllGroceries:
    return everything(db, user)


@router.patch("")
def patch_groceries(
    changes: SeenGroceryChanges, user: CurrentUser, db: DbSession
) -> ChangedGroceries:
    done = change_groceries(db, user.id, changes)
    return ChangedGroceries(
        items=read_groceries(db, user.id),
        usual=read_usual(db, user.id),
        removed=done.removed,
        not_found=done.not_found,
    )


@router.post("/removed/{item_id}/restore")
def restore(item_id: uuid.UUID, user: CurrentUser, db: DbSession) -> AllGroceries:
    restore_item(db, user.id, item_id)
    return everything(db, user)


@router.post("/ticks")
def post_ticks(ticks: Ticks, user: CurrentUser, db: DbSession) -> AllGroceries:
    tick_items(db, user.id, ticks.ticks)
    return everything(db, user)


class SuggestedItem(BaseModel):
    name: str
    unit: Unit | None = Field(description="What it is usually measured in, if in anything.")


@router.get("/suggestions")
def suggest_items(user: CurrentUser, db: DbSession) -> list[SuggestedItem]:
    """Items to suggest: those in the household's recipes and groceries, what most recipes use
    first."""
    recipes: defaultdict[str, set[uuid.UUID]] = defaultdict(set)
    units: defaultdict[str, Counter[str]] = defaultdict(Counter)
    lines = select(RecipeIngredient.recipe_id, RecipeIngredient.item, RecipeIngredient.unit)
    for recipe_id, item, unit in db.execute(lines.join(Recipe).where(can_read(user.id))):
        name = item_name(item)
        recipes[name].add(recipe_id)
        if unit is not None:
            units[name][unit] += 1
    for there in db.scalars(household_items(user.id)):
        recipes[there.name].update()  # also without a recipe
        units[there.name].update(there.amounts.keys())
    for usual in read_usual(db, user.id):
        recipes[usual.name].update()
    return [
        SuggestedItem(
            name=name, unit=max(UNITS, key=units[name].__getitem__) if units[name] else None
        )
        for name in sorted(recipes, key=lambda name: (-len(recipes[name]), name))
    ]
