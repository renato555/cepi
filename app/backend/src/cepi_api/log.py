"""What a person ate, day by day, and their daily targets.

Both are private: every function takes the person and touches only what is theirs. The API's routes
and the MCP's tools call the same ones. An entry keeps its own numbers; its recipe is only a link,
which works while the person can read the recipe. See docs/plans/nutrition.md.
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, NamedTuple, Self

from fastapi import APIRouter, Depends, status
from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.orm import Session

from cepi_api.auth import CurrentUser
from cepi_api.db import get_session
from cepi_api.ingredients import WRITE_CONFIG, Storable
from cepi_api.models import LogEntry, NutritionTargets, Recipe, User
from cepi_api.nutrition import (
    CALORIES,
    CARBS,
    FAT,
    MAX_EATEN,
    NUTRIENTS,
    PROTEIN,
    EatenNutrition,
    Nutrient,
    SomeNutrition,
    each,
    rounded,
    values_of,
    write_values,
)
from cepi_api.recipes import can_read
from cepi_api.saving import RecipeNotFound

router = APIRouter(prefix="/api")

DbSession = Annotated[Session, Depends(get_session)]

MAX_SERVINGS_EATEN = 20
MAX_TARGET = 20_000
WEEK = 7
# How many entries one call can add, change or delete.
MAX_CHANGES = 50
# How many different names the app gets to suggest from.
RECENT = 200

# The limits keep the days around it within what dates can be.
Day = Annotated[
    date,
    Field(
        ge=date(2000, 1, 1),
        le=date(2100, 12, 31),
        description="The calendar date as the person sees it.",
        examples=["2026-12-22"],
    ),
]
EntryName = Annotated[str, StringConstraints(min_length=1, max_length=200), Storable]
ServingsEaten = Annotated[
    float,
    Field(strict=True, ge=0.001, le=MAX_SERVINGS_EATEN),
    AfterValidator(lambda servings: round(servings, 3)),  # as the database keeps them
]


class EntryNotFound(LookupError):
    """The person has no such entry. Someone else's is no different from a missing one."""


class LogRefused(ValueError):
    """It can't be logged like this; the message says why, for the person or Claude."""


# --- writing --------------------------------------------------------------------------------------


class NewEntry(BaseModel):
    """Something eaten: from a recipe, with the servings, or anything else, with a name and what
    it contained."""

    model_config = WRITE_CONFIG

    day: Day
    name: EntryName | None = Field(
        default=None, description="What it was. Left out for a recipe, it is the recipe's title."
    )
    nutrition: EatenNutrition | None = Field(
        default=None,
        description="What was eaten in all. Left out for a recipe, it follows from the servings.",
    )
    recipe_id: uuid.UUID | None = Field(
        default=None, description="The recipe's id, when it was one of the saved recipes."
    )
    servings: ServingsEaten | None = Field(
        default=None, description="How many servings of the recipe were eaten; only with one."
    )


class EntryChange(BaseModel):
    """What to change in an entry; what is left out stays."""

    model_config = WRITE_CONFIG

    day: Day | None = None
    name: EntryName | None = None
    nutrition: EatenNutrition | None = Field(
        default=None, description="Replaces all four values; the ones left out become unknown."
    )
    servings: ServingsEaten | None = Field(
        default=None,
        description="Only for an entry from a recipe. Without `nutrition`, the entry's own values "
        "are scaled to it.",
    )


class NamedEntryChange(EntryChange):
    """What to correct in one entry of the log; what is left out stays."""

    id: uuid.UUID = Field(description="The entry's id, from the log.")


def _readable_recipe(db: Session, user: User, recipe_id: uuid.UUID) -> Recipe:
    recipe = db.scalar(select(Recipe).where(Recipe.id == recipe_id, can_read(user.id)))
    if recipe is None:
        raise RecipeNotFound
    return recipe


def _add(db: Session, user: User, new: NewEntry) -> LogEntry:
    """Log it. Raises `RecipeNotFound` when the person can't read the recipe."""
    entry = LogEntry(user_id=user.id, day=new.day)
    if new.recipe_id is None:
        if new.name is None or new.nutrition is None:
            raise LogRefused("Without a recipe, an entry needs a name and what it contained.")
        if new.servings is not None:
            raise LogRefused("Servings are only for an entry from a recipe.")
        entry.name = new.name
        write_values(entry, values_of(new.nutrition))
    else:
        recipe = _readable_recipe(db, user, new.recipe_id)
        servings = new.servings
        if servings is None:
            raise LogRefused("Say how many servings of the recipe were eaten.")
        if new.nutrition is None and recipe.calories is None:
            raise LogRefused("This recipe has no nutrition, so it can't be logged by its servings.")
        entry.name = new.name or recipe.title
        entry.recipe_id = recipe.id
        entry.servings = servings
        eaten = values_of(new.nutrition) if new.nutrition else each(recipe, lambda v: v * servings)
        write_values(entry, eaten)
    db.add(entry)
    return entry


def _lock_entry(db: Session, user: User, entry_id: uuid.UUID) -> LogEntry:
    entry = db.scalar(
        select(LogEntry)
        .where(LogEntry.id == entry_id, LogEntry.user_id == user.id)
        .with_for_update()
    )
    if entry is None:
        raise EntryNotFound
    return entry


def _change(db: Session, user: User, entry_id: uuid.UUID, change: EntryChange) -> LogEntry:
    entry = _lock_entry(db, user, entry_id)
    if change.servings is not None:
        if entry.servings is None:
            raise LogRefused("This entry isn't from a recipe, so it has no servings.")
        if change.nutrition is None:
            factor = change.servings / entry.servings
            scaled = each(entry, lambda value: value * factor)
            if any(value is not None and value > MAX_EATEN for value in scaled.values()):
                raise LogRefused("That is more than an entry can hold.")
            write_values(entry, scaled)
        entry.servings = change.servings
    if change.nutrition is not None:
        write_values(entry, values_of(change.nutrition))
    if change.day is not None:
        entry.day = change.day
    if change.name is not None:
        entry.name = change.name
    return entry


def add_entry(db: Session, user: User, new: NewEntry) -> LogEntry:
    entry = _add(db, user, new)
    db.commit()
    return entry


def change_entry(db: Session, user: User, entry_id: uuid.UUID, change: EntryChange) -> LogEntry:
    entry = _change(db, user, entry_id, change)
    db.commit()
    return entry


def delete_entry(db: Session, user: User, entry_id: uuid.UUID) -> None:
    db.delete(_lock_entry(db, user, entry_id))
    db.commit()


class LogChanges(BaseModel):
    """Changes to some entries; all others stay as they are."""

    model_config = WRITE_CONFIG

    add: list[NewEntry] = Field(default=[], max_length=MAX_CHANGES)
    change: list[NamedEntryChange] = Field(default=[], max_length=MAX_CHANGES)
    delete: list[uuid.UUID] = Field(default=[], max_length=MAX_CHANGES)

    @model_validator(mode="after")
    def _check_ids(self) -> Self:
        ids = [change.id for change in self.change] + self.delete
        if len(set(ids)) < len(ids):
            raise PydanticCustomError("entry_twice", "Name each entry only once")
        return self


class ChangedLog(NamedTuple):
    added: list[LogEntry]
    changed: list[LogEntry]
    deleted: list[uuid.UUID]
    not_found: list[uuid.UUID]


def change_log(db: Session, user: User, changes: LogChanges) -> ChangedLog:
    """Makes all the changes, except to entries that aren't there. When one isn't possible, it
    raises what the functions above raise, and makes none."""
    done = ChangedLog([], [], [], [])
    for change in changes.change:
        try:
            done.changed.append(_change(db, user, change.id, change))
        except EntryNotFound:
            done.not_found.append(change.id)
    for entry_id in changes.delete:
        try:
            db.delete(_lock_entry(db, user, entry_id))
            done.deleted.append(entry_id)
        except EntryNotFound:
            done.not_found.append(entry_id)
    now = datetime.now(UTC)
    for number, new in enumerate(changes.add):
        entry = _add(db, user, new)
        entry.created_at = now + timedelta(microseconds=number)  # in the order they were named
        done.added.append(entry)
    db.commit()
    return done


# --- targets --------------------------------------------------------------------------------------


def _target(description: str):
    return Field(default=None, strict=True, ge=1, le=MAX_TARGET, description=description)


class NewTargets(BaseModel):
    """What the person wants to eat a day. A value that is null has no target."""

    model_config = WRITE_CONFIG

    calories: float | None = _target(CALORIES)
    protein: float | None = _target(PROTEIN)
    carbs: float | None = _target(CARBS)
    fat: float | None = _target(FAT)


def read_targets(db: Session, user_id: uuid.UUID) -> SomeNutrition:
    row = db.get(NutritionTargets, user_id)
    return SomeNutrition.model_validate(row) if row else SomeNutrition()


def save_targets(db: Session, user_id: uuid.UUID, targets: NewTargets) -> SomeNutrition:
    """Replace all four; the last save wins."""
    values = each(targets, lambda value: value)
    db.execute(
        insert(NutritionTargets)
        .values(user_id=user_id, **values)
        .on_conflict_do_update(index_elements=[NutritionTargets.user_id], set_=values)
    )
    db.commit()
    return SomeNutrition(**values)


# --- reading --------------------------------------------------------------------------------------


class LinkedRecipe(BaseModel):
    id: uuid.UUID
    address: str = Field(description="The last part of its page's address, `/recipes/<address>`.")


class Entry(BaseModel):
    id: uuid.UUID
    day: date
    name: str
    nutrition: SomeNutrition = Field(description="What was eaten in all; null is unknown.")
    servings: float | None = Field(description="Null when it didn't come from a recipe.")
    recipe: LinkedRecipe | None = Field(
        description="Where it came from; null as well when that can't be read any more."
    )


class Sum(BaseModel):
    """A total or an average."""

    nutrition: SomeNutrition = Field(description="Null when nothing is known about the value.")
    incomplete: list[Nutrient] = Field(
        description="The values that some entry doesn't say, so there was more than this."
    )


class LoggedDay(BaseModel):
    day: date
    entries: list[Entry]
    total: Sum


class DayTotal(BaseModel):
    day: date
    total: Sum | None = Field(description="Null when nothing was logged.")


class LogPage(BaseModel):
    """One day of the log, and the 7 days up to it."""

    day: date
    entries: list[Entry]
    total: Sum
    targets: SomeNutrition
    week: list[DayTotal] = Field(description="Oldest first; the last one is the day itself.")
    average: Sum | None = Field(description="Over the days of the week that have entries.")


def _entries(user: User):
    """The person's entries, each with its recipe if they can read it."""
    return (
        select(LogEntry, Recipe)
        .outerjoin(Recipe, and_(Recipe.id == LogEntry.recipe_id, can_read(user.id)))
        .where(LogEntry.user_id == user.id)
    )


def _describe(entry: LogEntry, recipe: Recipe | None) -> Entry:
    return Entry(
        id=entry.id,
        day=entry.day,
        name=entry.name,
        nutrition=SomeNutrition(**values_of(entry)),
        servings=entry.servings,
        recipe=LinkedRecipe(id=recipe.id, address=recipe.address) if recipe else None,
    )


def describe_entry(db: Session, user: User, entry: LogEntry) -> Entry:
    found, recipe = db.execute(_entries(user).where(LogEntry.id == entry.id)).one()
    return _describe(found, recipe)


def _sum(parts: Iterable[Sum | Entry], *, over: int = 1) -> Sum:
    """The parts added up and divided by `over`. What a part doesn't say counts as nothing, and
    makes the value incomplete."""
    parts = list(parts)
    nutrition: dict[str, float | None] = {}
    incomplete: list[Nutrient] = []
    for nutrient in NUTRIENTS:
        values = [getattr(part.nutrition, nutrient) for part in parts]
        known = [value for value in values if value is not None]
        nutrition[nutrient] = rounded(sum(known) / over) if known or not values else None
        if len(known) < len(values) or any(
            isinstance(part, Sum) and nutrient in part.incomplete for part in parts
        ):
            incomplete.append(nutrient)
    return Sum(nutrition=SomeNutrition(**nutrition), incomplete=incomplete)


def read_days(db: Session, user: User, last: date, days: int) -> list[LoggedDay]:
    """The days up to and including `last`, oldest first, also those without entries."""
    first = last - timedelta(days=days - 1)
    rows = db.execute(
        _entries(user)
        .where(LogEntry.day.between(first, last))
        .order_by(LogEntry.created_at, LogEntry.id)
    )
    by_day: dict[date, list[Entry]] = {first + timedelta(days=n): [] for n in range(days)}
    for entry, recipe in rows:
        by_day[entry.day].append(_describe(entry, recipe))
    return [
        LoggedDay(day=day, entries=entries, total=_sum(entries)) for day, entries in by_day.items()
    ]


def average(days: Sequence[LoggedDay]) -> Sum | None:
    """Per day, over the days that have entries; None when none has."""
    logged = [day.total for day in days if day.entries]
    return _sum(logged, over=len(logged)) if logged else None


def recent_entries(db: Session, user: User) -> list[Entry]:
    """The last entry of every name, however it is capitalised, the latest first."""
    name = func.lower(LogEntry.name)
    newest = (
        select(LogEntry.id, LogEntry.created_at)
        .where(LogEntry.user_id == user.id)
        .ext(distinct_on(name))
        .order_by(name, LogEntry.created_at.desc(), LogEntry.id)
        .subquery()
    )
    rows = db.execute(
        _entries(user)
        .join(newest, newest.c.id == LogEntry.id)
        .order_by(newest.c.created_at.desc(), LogEntry.id)
        .limit(RECENT)
    )
    return [_describe(entry, recipe) for entry, recipe in rows]


# --- the app's routes -----------------------------------------------------------------------------


def _entry_id(entry_id: str) -> uuid.UUID:
    try:
        return uuid.UUID(entry_id)
    except ValueError:  # an id nobody has
        raise EntryNotFound from None


EntryId = Annotated[uuid.UUID, Depends(_entry_id)]


@router.get("/log")
def get_log(day: Day, user: CurrentUser, db: DbSession) -> LogPage:
    week = read_days(db, user, day, WEEK)
    return LogPage(
        **week[-1].model_dump(),
        targets=read_targets(db, user.id),
        week=[DayTotal(day=d.day, total=d.total if d.entries else None) for d in week],
        average=average(week),
    )


@router.get("/log/recent")
def get_recent_entries(user: CurrentUser, db: DbSession) -> list[Entry]:
    """What the person logged before, one entry per name, to log it again."""
    return recent_entries(db, user)


@router.post("/log", status_code=status.HTTP_201_CREATED)
def post_entry(new: NewEntry, user: CurrentUser, db: DbSession) -> Entry:
    return describe_entry(db, user, add_entry(db, user, new))


@router.patch("/log/{entry_id}")
def patch_entry(entry_id: EntryId, change: EntryChange, user: CurrentUser, db: DbSession) -> Entry:
    return describe_entry(db, user, change_entry(db, user, entry_id, change))


@router.delete("/log/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_entry(entry_id: EntryId, user: CurrentUser, db: DbSession) -> None:
    delete_entry(db, user, entry_id)


@router.get("/targets")
def get_targets(user: CurrentUser, db: DbSession) -> SomeNutrition:
    return read_targets(db, user.id)


@router.put("/targets")
def put_targets(targets: NewTargets, user: CurrentUser, db: DbSession) -> SomeNutrition:
    """Replaces all four; a value left out has no target."""
    return save_targets(db, user.id, targets)
