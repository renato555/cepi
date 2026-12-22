"""What is on a household's shopping list, and why: the rules every change of it follows.

An item is on the list while something asks for it: someone added it, a planned meal still needs it,
or the pantry has it as low or out. Its amount is what was added by hand and what the meals still
need, by unit. The pantry (`pantry`) and joining a household (`households`) change the list through
this module; everything else about it is in `shopping`. See docs/plans/shopping-list.md.
"""

import math
import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
from typing import NamedTuple

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from cepi_api.ingredients import UNITS
from cepi_api.models import (
    PlannedMeal,
    RemovedShoppingItem,
    ShoppingChoice,
    ShoppingItem,
    ShoppingMeal,
    ShoppingMealNeed,
)

# Together these keep a whole list below what Claude Code takes from a tool (25,000 tokens).
MAX_ITEMS = 300
MAX_NOTE = 100
# How long a removed item can be brought back, at least.
KEEP_REMOVED = timedelta(hours=1)

# How much of something, by unit. The unit of an ingredient without an amount is "".
Amounts = dict[str, float]


class ListError(ValueError):
    """This change to the shopping list isn't possible and nothing was changed; the message says
    why."""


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
    """In a fixed order, without what has no amount."""
    return {unit: shown(amounts[unit], unit) for unit in UNITS if amounts.get(unit, 0) > 1e-6}


def add_up(*several: Mapping[str, float]) -> Amounts:
    total: defaultdict[str, float] = defaultdict(float)
    for amounts in several:
        for unit, amount in amounts.items():
            total[unit] += amount
    return dict(total)


def still_needed(need: ShoppingMealNeed) -> float:
    """How much of it is on the list for this meal."""
    left = 0 if need.left_out else need.needed - need.got
    return left if left > 1e-6 else 0


# --- the list -------------------------------------------------------------------------------------


class NeedKey(NamedTuple):
    """One ingredient of a meal: the item, its unit, and whether the recipe can do without."""

    name: str
    unit: str
    optional: bool


class Followed(NamedTuple):
    """What following one meal does to the list, by item."""

    more: dict[str, Amounts]
    less: dict[str, Amounts]
    # What it needs more of but the list leaves out, because it is at home or optional.
    left_out: dict[str, Amounts]


class OpenList:
    """A household's list, to read or to change. Changing needs `hold_household_alone` first, or
    the lock on all households; the caller commits."""

    def __init__(self, db: Session, household_id: uuid.UUID) -> None:
        self.db = db
        self.household_id = household_id
        self.items = {
            item.name: item
            for item in db.scalars(
                select(ShoppingItem)
                .where(ShoppingItem.household_id == household_id)
                .order_by(ShoppingItem.name)
                .execution_options(populate_existing=True)
            )
        }
        self._at_first = len(self.items)
        # Off the list since it was opened, but not gone from the database yet.
        self.dropped: dict[str, ShoppingItem] = {}
        self.needs: defaultdict[str, list[ShoppingMealNeed]] = defaultdict(list)
        for need in db.scalars(
            select(ShoppingMealNeed)
            .join(ShoppingMeal)
            .where(
                ShoppingMeal.household_id == household_id,
                ShoppingMealNeed.needed > ShoppingMealNeed.got,
                ~ShoppingMealNeed.left_out,
            )
            .order_by(ShoppingMeal.day, ShoppingMeal.meal_id)
            .execution_options(populate_existing=True)
        ):
            self.needs[need.name].append(need)

    def amounts(self, name: str) -> Amounts:
        """What is on the list of this item."""
        meals = ({need.unit: still_needed(need)} for need in self.needs[name])
        return add_up(self.items[name].own, *meals)

    def check_room(self) -> None:
        """After a change. There can be more after someone joined; then it can't get longer."""
        if len(self.items) > max(MAX_ITEMS, self._at_first):
            raise ListError(
                f"A shopping list can have at most {MAX_ITEMS} items. Nothing was changed; remove "
                "some from the list first."
            )

    def _more(self, name: str) -> ShoppingItem:
        """The item, about to be needed (more): nobody has all of it in the basket yet."""
        item = self.items.get(name)
        if item is None:
            # One that only just went is used again: a list has a name once, also in the database.
            item = self.dropped.pop(name, None) or ShoppingItem(
                id=uuid.uuid4(), household_id=self.household_id, name=name, version=0
            )
            item.by_hand = item.restock = False
            item.own, item.note = {}, ""
            self.db.add(item)
            self.items[name] = item
        item.ticked = False
        item.version += 1
        return item

    def _drop_if_unwanted(self, name: str) -> None:
        item = self.items.get(name)
        if item is None or item.by_hand or item.restock:
            return
        if any(still_needed(need) for need in self.needs[name]):
            return
        del self.items[name]
        if item in self.db.new:
            self.db.expunge(item)
        else:
            self.db.delete(item)
            self.dropped[name] = item

    # --- by hand

    def add(self, name: str, amounts: Mapping[str, float]) -> ShoppingItem:
        """Adds it, or more of it."""
        item = self._more(name)
        item.by_hand = True
        item.own = add_up(item.own, amounts)
        return item

    def set_amounts(self, name: str, wanted: Mapping[str, float]) -> None:
        """Makes the whole amount this, whoever asked for it: a member knows how much to buy."""
        item = self.items[name]
        now = self.amounts(name)
        own = dict(item.own)
        more = False
        for unit in {*wanted, *now} - {""}:
            change = wanted.get(unit, 0) - now.get(unit, 0)
            if change > 1e-6:
                own[unit] = own.get(unit, 0) + change
                more = True
                continue
            # Less: first what was added by hand, then what the last meals need.
            less = -change
            taken = min(less, own.get(unit, 0))
            own[unit] = own.get(unit, 0) - taken
            less -= taken
            for need in reversed(self.needs[name]):
                if need.unit == unit:
                    taken = min(less, still_needed(need))
                    need.got += taken
                    less -= taken
        item.own = {unit: amount for unit, amount in own.items() if amount > 1e-6}
        # It stays on the list, whatever becomes of the meals.
        if more or not (item.restock or any(still_needed(need) for need in self.needs[name])):
            item.by_hand = True
        if more:
            self._more(name)

    def take_off(self, name: str) -> list[dict]:
        """Takes the item off the list because it was bought or isn't wanted: the meals don't ask
        for it again. Returns what it had from each meal."""
        taken = []
        for need in self.needs.pop(name, []):
            if left := still_needed(need):
                taken.append(
                    {
                        "meal_id": str(need.meal_id),
                        "unit": need.unit,
                        "optional": need.optional,
                        "amount": left,
                    }
                )
                need.got = need.needed
        self.db.delete(self.items.pop(name))
        return taken

    def remove(self, name: str) -> None:
        """Takes it off, so that `bring_back` can undo that for a while."""
        item = self.items[name]
        contents = {
            "name": item.name,
            "by_hand": item.by_hand,
            "restock": item.restock,
            "own": item.own,
            "note": item.note,
            "ticked": item.ticked,
            "version": item.version,
        }
        now = datetime.now(UTC)
        self.db.execute(
            delete(RemovedShoppingItem).where(
                RemovedShoppingItem.household_id == self.household_id,
                RemovedShoppingItem.removed_at < now - KEEP_REMOVED,
            )
        )
        self.db.add(
            RemovedShoppingItem(
                id=item.id,
                household_id=self.household_id,
                item=contents,
                from_meals=self.take_off(name),
                removed_at=now,
            )
        )

    def bring_back(self, item_id: uuid.UUID) -> None:
        """Undoes a removal. If the item was added again since, the two add up. What it had from a
        meal that went in the meantime isn't needed any more."""
        removed = self.db.scalar(
            select(RemovedShoppingItem).where(
                RemovedShoppingItem.id == item_id,
                RemovedShoppingItem.household_id == self.household_id,
            )
        )
        if removed is None:
            if any(item.id == item_id for item in self.items.values()):
                return  # someone was faster
            raise ListError("This item can't be brought back any more. Add it again.")
        item = ShoppingItem(id=removed.id, household_id=self.household_id, **removed.item)
        for taken in removed.from_meals:
            need = self.db.get(
                ShoppingMealNeed,
                (uuid.UUID(taken["meal_id"]), item.name, taken["unit"], taken["optional"]),
            )
            if need is not None:
                need.got = max(0, need.got - taken["amount"])
                if need not in self.needs[item.name]:
                    self.needs[item.name].append(need)
        self.db.delete(removed)
        if item.name in self.items:
            self._merge(item)
        else:
            self.db.add(item)
            self.items[item.name] = item
            self._drop_if_unwanted(item.name)

    def _merge(self, other: ShoppingItem) -> None:
        """Adds what another row for the same item says. What the meals need of it is counted with
        the list already."""
        item = self.items[other.name]
        ticked = item.ticked and other.ticked
        self._more(other.name)
        item.ticked = ticked
        item.by_hand = item.by_hand or other.by_hand
        item.restock = item.restock or other.restock
        item.own = add_up(item.own, other.own)
        if not item.note:
            item.note = other.note
        elif other.note and other.note != item.note:
            both = f"{item.note}; {other.note}"
            item.note = both if len(both) <= MAX_NOTE else item.note

    # --- the pantry

    def restock(self, name: str) -> None:
        """The pantry has it as low or out from now on, or again."""
        item = self.items.get(name)
        if item is None or not item.restock:
            self._more(name).restock = True

    def stocked(self, name: str) -> None:
        """It is at home, or the pantry doesn't keep track of it any more."""
        if (item := self.items.get(name)) is not None and item.restock:
            item.restock = False
            self._drop_if_unwanted(name)

    # --- meals

    def follow(
        self,
        meal: ShoppingMeal,
        needs: Mapping[NeedKey, float],
        leave_out: Iterable[NeedKey],
    ) -> Followed:
        """Makes the list ask for what the meal needs now. Of an ingredient that it needed before,
        only the difference counts, and `leave_out` only for what was left out before too."""
        leave_out = set(leave_out)
        did = Followed({}, {}, {})
        before = {NeedKey(each.name, each.unit, each.optional): each for each in meal.needs}

        def note(what: dict[str, Amounts], key: NeedKey, amount: float) -> None:
            what[key.name] = add_up(what.get(key.name, {}), {key.unit: amount})

        for key in dict.fromkeys([*before, *needs]):
            needed = round(needs.get(key, 0), 6)
            need = before.get(key)
            if need is None:
                need = ShoppingMealNeed(**key._asdict(), needed=0, got=0, left_out=key in leave_out)
                meal.needs.append(need)
            more = needed - need.needed
            if abs(more) < 1e-3:
                continue
            if need.left_out and more > 0:
                if key in leave_out:
                    note(did.left_out, key, more)
                else:
                    need.left_out = False
                    need.got = need.needed
            on_list = still_needed(need)
            item = self.items.get(key.name)
            if more < 0 and on_list and item is not None and item.ticked:
                # It is in the basket: what was taken stays, and counts as bought for this meal.
                item.own = add_up(item.own, {key.unit: on_list} if key.unit else {})
                item.by_hand = True
                need.got = need.needed
                need.needed = needed
                continue
            need.needed = needed
            change = still_needed(need) - on_list
            if need not in self.needs[key.name]:
                self.needs[key.name].append(need)
            if change > 0:
                self._more(key.name)
                note(did.more, key, change)
            elif change < 0:
                note(did.less, key, -change)
                self._drop_if_unwanted(key.name)
        return did


# --- what a household decided about items ---------------------------------------------------------


def choices(db: Session, household_id: uuid.UUID) -> dict[str, ShoppingChoice]:
    rows = db.scalars(select(ShoppingChoice).where(ShoppingChoice.household_id == household_id))
    return {row.name: row for row in rows}


# --- joining a household --------------------------------------------------------------------------


def bring_along(db: Session, left: uuid.UUID, joined: uuid.UUID, today: date) -> None:
    """Adds the list of the household `left` to that of `joined`; for the lock on all households,
    and before the meals of `left` move. The meals planned from `today` on come along
    (`households`), so the list goes on following them; what it had from earlier ones counts as
    added by hand."""
    theirs, ours = OpenList(db, left), OpenList(db, joined)
    coming = select(PlannedMeal.id).where(
        PlannedMeal.household_id == left,
        PlannedMeal.day >= today,
        PlannedMeal.removed_at.is_(None),
    )
    covered = db.scalars(select(ShoppingMeal).where(ShoppingMeal.household_id == left)).all()
    coming_ids = set(db.scalars(coming))
    for meal in covered:
        if meal.day >= today or meal.meal_id in coming_ids:
            meal.household_id = joined
            continue
        for need in meal.needs:
            if amount := still_needed(need):
                item = theirs.items[need.name]
                item.own = add_up(item.own, {need.unit: amount} if need.unit else {})
                item.by_hand = True
        db.delete(meal)

    for name, item in theirs.items.items():
        if name in ours.items:
            ours._merge(item)
            db.delete(item)
        else:
            item.household_id = joined

    known = choices(db, joined)
    for name, choice in choices(db, left).items():
        if name not in known:
            db.add(
                ShoppingChoice(
                    household_id=joined, name=name, section=choice.section, place=choice.place
                )
            )
        else:
            known[name].section = known[name].section or choice.section
            known[name].place = known[name].place or choice.place
    db.flush()
