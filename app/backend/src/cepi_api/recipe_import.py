"""Import recipe folders (`<folder>/<slug>/recipe.json` + photo) into the database for one owner.

Each `recipe.json` is validated against `recipes/recipe.schema.json`; invalid recipes are reported
and skipped, the rest still import. The folder name is the slug: an existing recipe of the same
owner with that slug is updated in place, and one that already matches is left untouched (so a
second run changes nothing, not even `updated_at`). Recipes in the database that are not in the
folder, and a stored photo whose folder has none, are kept. Tags are validated but not stored.
Translation files (`recipe.hr.json`), `recipe.html` and `manifest.json` are ignored.
"""

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cepi_api.config import WORKTREE_ROOT
from cepi_api.models import Recipe, RecipeImage, User

SCHEMA_PATH = WORKTREE_ROOT / "recipes" / "recipe.schema.json"

# Lowercase, hyphenated: what a folder name must look like to become a slug.
SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SLUG_MAX_LENGTH = 200

# Tried in this order; the first one present is the photo.
IMAGE_FILES = ("image.jpg", "image.png", "image.webp")
MAX_IMAGE_BYTES = 5 * 1024 * 1024

_TIME_PATTERN = re.compile(
    r"^\s*(?:(?P<hours>\d+)\s*(?:h|hr|hrs|hour|hours))?"
    r"\s*(?:(?P<minutes>\d+)\s*(?:m|min|mins|minute|minutes))?\s*$",
    re.IGNORECASE,
)


def parse_minutes(value: str) -> int:
    """Minutes in a schema time: "1 hr 15 min" → 75, "45 min" → 45. Raises ValueError."""
    match = _TIME_PATTERN.match(value)
    if not match or (match["hours"] is None and match["minutes"] is None):
        raise ValueError(f"{value!r} is not a time like '45 min', '1 hr' or '1 hr 15 min'")
    return int(match["hours"] or 0) * 60 + int(match["minutes"] or 0)


def format_minutes(minutes: int) -> str:
    """The schema's format back: 75 → "1 hr 15 min", 60 → "1 hr", 0 → "0 min"."""
    hours, rest = divmod(minutes, 60)
    if hours and rest:
        return f"{hours} hr {rest} min"
    if hours:
        return f"{hours} hr"
    return f"{rest} min"


@lru_cache
def _validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _sniff_image_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


class InvalidRecipe(Exception):
    """A recipe folder that can't be imported; the message is the reason shown to the user."""


class OwnerNotFound(Exception):
    """The owner email has no user row yet, i.e. that person has never signed in."""


@dataclass(frozen=True)
class Photo:
    content_type: str
    data: bytes


@dataclass(frozen=True)
class RecipeFolder:
    """One recipe folder, read and validated: column values ready for a `Recipe` row."""

    slug: str
    fields: dict[str, Any]
    photo: Photo | None


def read_recipe_folder(path: Path) -> RecipeFolder:
    """Read and validate `<path>/recipe.json` and its photo. Raises InvalidRecipe."""
    slug = path.name
    if not SLUG_PATTERN.match(slug) or len(slug) > SLUG_MAX_LENGTH:
        raise InvalidRecipe("folder name is not a lowercase hyphenated slug")

    recipe_file = path / "recipe.json"
    if not recipe_file.is_file():
        raise InvalidRecipe("no recipe.json")
    try:
        recipe = json.loads(recipe_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise InvalidRecipe(f"recipe.json is not valid JSON: {error}") from error

    errors = sorted(_validator().iter_errors(recipe), key=lambda e: list(e.absolute_path))
    if errors:
        reasons = "; ".join(
            f"{'/'.join(str(p) for p in e.absolute_path) or 'recipe'}: {e.message}" for e in errors
        )
        raise InvalidRecipe(f"does not match recipe.schema.json: {reasons}")

    try:
        prep_minutes = parse_minutes(recipe["prep_time"])
        cook_minutes = parse_minutes(recipe["cook_time"])
    except ValueError as error:
        raise InvalidRecipe(str(error)) from error

    photo = None
    for name in IMAGE_FILES:
        image_file = path / name
        if not image_file.is_file():
            continue
        size = image_file.stat().st_size
        if size > MAX_IMAGE_BYTES:
            raise InvalidRecipe(f"{name} is {size / 1024 / 1024:.1f} MB, more than 5 MB")
        data = image_file.read_bytes()
        content_type = _sniff_image_type(data)
        if content_type is None:
            raise InvalidRecipe(f"{name} is not a JPEG, PNG or WebP image")
        photo = Photo(content_type=content_type, data=data)
        break

    return RecipeFolder(
        slug=slug,
        fields={
            "title": recipe["title"],
            "description": recipe["description"],
            "servings": recipe["servings"],
            "prep_minutes": prep_minutes,
            "cook_minutes": cook_minutes,
            "ingredients": recipe["ingredients"],
            "instructions": recipe["instructions"],
            "notes": recipe.get("notes", []),
        },
        photo=photo,
    )


@dataclass
class ImportResult:
    created: list[str] = field(default_factory=list)
    updated: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    # (slug or folder name, reason)
    skipped: list[tuple[str, str]] = field(default_factory=list)


def find_owner(session: Session, email: str) -> User:
    """The user with this email (case-insensitive). Raises OwnerNotFound."""
    user = session.scalar(select(User).where(func.lower(User.email) == email.strip().lower()))
    if user is None:
        raise OwnerNotFound(
            f"No CEPI user with the email {email.strip()!r}. "
            "They must sign in to the app once before recipes can be imported for them."
        )
    return user


def _apply(recipe: Recipe, folder: RecipeFolder) -> bool:
    """Bring an existing recipe in line with its folder. True when anything changed."""
    changed = False
    for name, value in folder.fields.items():
        if getattr(recipe, name) != value:
            setattr(recipe, name, value)
            changed = True
    photo = folder.photo
    if photo is not None:
        if recipe.image is None:
            recipe.image = RecipeImage(content_type=photo.content_type, data=photo.data)
            changed = True
        elif recipe.image.data != photo.data or recipe.image.content_type != photo.content_type:
            recipe.image.content_type = photo.content_type
            recipe.image.data = photo.data
            changed = True
    return changed


def import_recipes(session: Session, folder: Path, owner_email: str) -> ImportResult:
    """Import every recipe folder under `folder` for the owner; commits recipe by recipe."""
    if not folder.is_dir():
        raise NotADirectoryError(f"{folder} is not a folder")
    owner = find_owner(session, owner_email)
    existing = {
        recipe.slug: recipe
        for recipe in session.scalars(select(Recipe).where(Recipe.owner_id == owner.id))
    }

    result = ImportResult()
    for path in sorted(p for p in folder.iterdir() if p.is_dir()):
        if path.name.startswith((".", "_")):
            continue
        try:
            recipe_folder = read_recipe_folder(path)
        except InvalidRecipe as error:
            result.skipped.append((path.name, str(error)))
            continue

        recipe = existing.get(recipe_folder.slug)
        if recipe is None:
            recipe = Recipe(owner_id=owner.id, slug=recipe_folder.slug, **recipe_folder.fields)
            if recipe_folder.photo is not None:
                recipe.image = RecipeImage(
                    content_type=recipe_folder.photo.content_type, data=recipe_folder.photo.data
                )
            session.add(recipe)
            result.created.append(recipe_folder.slug)
        elif _apply(recipe, recipe_folder):
            result.updated.append(recipe_folder.slug)
        else:
            result.unchanged.append(recipe_folder.slug)
        session.commit()
    return result
