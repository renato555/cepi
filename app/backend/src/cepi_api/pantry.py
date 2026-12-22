"""The household's pantry: what it has at home, for every member to read and change.

An item goes by its name, which is in a pantry once. The API's routes and the MCP's tools call the
same functions. Marking an item as low or out puts it on the shopping list (`shopping_items`). What
happens to a pantry when someone joins or leaves is in `households`. See docs/plans/pantry.md.
"""

import unicodedata
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Annotated, Literal, NamedTuple, Self

from fastapi import APIRouter, Depends
from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import select
from sqlalchemy.orm import Session

from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.households import hold_household_alone
from cepi_api.ingredients import WRITE_CONFIG, IngredientLine, Name, Storable
from cepi_api.models import PantryItem, Recipe, RecipeIngredient, User
from cepi_api.recipes import is_in_household
from cepi_api.shopping_items import OpenList

router = APIRouter(prefix="/api/pantry")

DbSession = Annotated[Session, Depends(get_session)]

# Together these keep a whole pantry below what Claude Code takes from a tool (25,000 tokens).
MAX_ITEMS = 300
MAX_NOTE = 100

State = Literal["in stock", "low", "out"]
Place = Literal["fridge", "freezer", "cupboard"]


class PantryError(ValueError):
    """This change to the pantry isn't possible and nothing was changed; the message says why."""


def item_name(name: str) -> str:
    """However it was typed, the same name is the same item."""
    return " ".join(unicodedata.normalize("NFC", name).lower().split())


ItemName = Annotated[Name, AfterValidator(item_name)]
Note = Annotated[str, Field(max_length=MAX_NOTE), Storable]


class ItemChange(BaseModel):
    """One item as it should be. What is left out stays as it is."""

    model_config = WRITE_CONFIG

    name: ItemName = Field(
        description=IngredientLine.model_fields["item"].description,
        examples=["egg", "olive oil", "leftover bean stew"],
    )
    state: State | None = Field(
        default=None,
        description="'low' and 'out' mean that it should be bought again, and put it on the "
        "shopping list. Something just bought is 'in stock'. Left out, a new item is in stock.",
    )
    place: Place | None = Field(
        default=None,
        description="Where it is kept. A new item needs one; without it, it isn't added.",
    )
    note: Note | None = Field(
        default=None,
        description="Anything short worth knowing. An empty text removes the note; do that when it "
        "no longer holds, for example after buying the item again.",
        examples=["2 cans", "open, use soon", "some fresh, some frozen"],
    )


class PantryChanges(BaseModel):
    """Changes to some items; all others stay as they are."""

    model_config = WRITE_CONFIG

    set: list[ItemChange] = Field(default=[], max_length=MAX_ITEMS)
    remove: list[ItemName] = Field(default=[], max_length=MAX_ITEMS)

    @model_validator(mode="after")
    def _check_names(self) -> Self:
        names = [change.name for change in self.set] + self.remove
        if len(set(names)) < len(names):
            raise PydanticCustomError("item_twice", "Name each item only once")
        return self


class Item(BaseModel):
    name: str
    state: State
    place: Place
    note: str = Field(description="Empty when there is none.")
    changed_at: datetime = Field(description="When it was last changed or confirmed.")


class Changed(NamedTuple):
    added: list[Item]
    changed: list[Item]
    removed: list[Item]
    not_found: list[str]


def _item(row: PantryItem) -> Item:
    return Item.model_validate(row, from_attributes=True)


def read_pantry(db: Session, user_id: uuid.UUID) -> list[Item]:
    """What the household this person is in now has, by name."""
    rows = db.scalars(
        select(PantryItem)
        .join(User, User.household_id == PantryItem.household_id)
        .where(User.id == user_id)
        .order_by(PantryItem.name)
        .execution_options(populate_existing=True)
    )
    return [_item(row) for row in rows]


def _open(db: Session, user_id: uuid.UUID) -> tuple[uuid.UUID, dict[str, PantryItem]]:
    """The person's household and its items by name, for a change. Until the transaction ends the
    person stays in it, and other changes to this pantry wait."""
    household_id = hold_household_alone(db, user_id)
    rows = db.scalars(select(PantryItem).where(PantryItem.household_id == household_id))
    return household_id, {row.name: row for row in rows}


def _check_room(count: int) -> None:
    if count > MAX_ITEMS:
        raise PantryError(
            f"A pantry can have at most {MAX_ITEMS} items. Nothing was changed; remove some first."
        )


def _tell_list(shopping: OpenList, name: str, state: str) -> None:
    if state == "in stock":
        shopping.stocked(name)
    else:
        shopping.restock(name)


def change_pantry(db: Session, user_id: uuid.UUID, changes: PantryChanges) -> Changed:
    """Makes all the changes, except to items that aren't there: those to remove, and those to
    change that have no place to be added to. Naming an item without changing it confirms it.
    The shopping list follows what is said about an item's state."""
    household_id, items = _open(db, user_id)
    shopping = OpenList(db, household_id)
    now = datetime.now(UTC)
    done = Changed([], [], [], [])

    for name in changes.remove:
        if (row := items.pop(name, None)) is None:
            done.not_found.append(name)
        else:
            done.removed.append(_item(row))
            db.delete(row)
            shopping.stocked(name)

    for change in changes.set:
        row = items.get(change.name)
        if row is not None:
            row.state = change.state or row.state
            row.place = change.place or row.place
            row.note = row.note if change.note is None else change.note
            row.changed_at = now
            done.changed.append(_item(row))
            if change.state is not None:
                _tell_list(shopping, row.name, row.state)
        elif change.place is None:
            done.not_found.append(change.name)
        else:
            row = PantryItem(
                household_id=household_id,
                name=change.name,
                state=change.state or "in stock",
                place=change.place,
                note=change.note or "",
                changed_at=now,
            )
            db.add(row)
            items[row.name] = row
            done.added.append(_item(row))
            _tell_list(shopping, row.name, row.state)

    if done.added:
        _check_room(len(items))
    shopping.check_room()
    db.commit()
    return done


def put_in_stock(db: Session, household_id: uuid.UUID, bought: Mapping[str, Place | None]) -> None:
    """What was just bought, each with the place for it if it isn't in the pantry yet. For
    `shopping`, which holds the household and commits."""
    now = datetime.now(UTC)
    rows = db.scalars(select(PantryItem).where(PantryItem.household_id == household_id))
    items = {row.name: row for row in rows}
    count = len(items)
    for name, place in bought.items():
        if (row := items.get(name)) is not None:
            row.state = "in stock"
            row.changed_at = now
        elif place is not None:
            count += 1
            db.add(
                PantryItem(
                    household_id=household_id,
                    name=name,
                    state="in stock",
                    place=place,
                    note="",
                    changed_at=now,
                )
            )
    if count > len(items):
        _check_room(count)


class RemovedItem(BaseModel):
    """An item as it was when it was removed."""

    model_config = WRITE_CONFIG

    name: ItemName
    state: State
    place: Place
    note: Note
    changed_at: AwareDatetime


def restore_item(db: Session, user_id: uuid.UUID, item: RemovedItem) -> None:
    """Undoes a removal: how old the item is stays known. Someone may have added it again since;
    then that one stays."""
    household_id, items = _open(db, user_id)
    if item.name not in items:
        _check_room(len(items) + 1)
        fields = item.model_dump() | {"changed_at": min(item.changed_at, datetime.now(UTC))}
        db.add(PantryItem(household_id=household_id, **fields))
        shopping = OpenList(db, household_id)
        _tell_list(shopping, item.name, item.state)
        shopping.check_room()
    db.commit()


# --- routes ---------------------------------------------------------------------------------------


class Pantry(BaseModel):
    items: list[Item] = Field(description="All of them, by name.")


class ChangedPantry(Pantry):
    """The pantry after a change."""

    removed: list[Item] = Field(description="As they were, to bring them back.")
    not_found: list[str] = Field(description="Items to change or remove that aren't there.")


@router.get("")
def get_pantry(user: CurrentUser, db: DbSession) -> Pantry:
    return Pantry(items=read_pantry(db, user.id))


@router.patch("")
def patch_pantry(changes: PantryChanges, user: CurrentUser, db: DbSession) -> ChangedPantry:
    done = change_pantry(db, user.id, changes)
    return ChangedPantry(
        items=read_pantry(db, user.id), removed=done.removed, not_found=done.not_found
    )


@router.post("/restore")
def restore(item: RemovedItem, user: CurrentUser, db: DbSession) -> Pantry:
    restore_item(db, user.id, item)
    return Pantry(items=read_pantry(db, user.id))


@router.get("/suggestions")
def suggest_names(user: CurrentUser, db: DbSession) -> list[str]:
    """Names to suggest for an item: those in the household's recipes and in its pantry."""
    in_recipes = (
        select(RecipeIngredient.item)
        .join(Recipe, Recipe.id == RecipeIngredient.recipe_id)
        .where(is_in_household(user.id))
    )
    in_pantry = select(PantryItem.name).join(User, User.household_id == PantryItem.household_id)
    return sorted(db.scalars(in_recipes.union(in_pantry.where(User.id == user.id))))
