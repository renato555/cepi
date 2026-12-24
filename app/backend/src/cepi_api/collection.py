"""CEPI's public recipes, for who runs CEPI: `python -m cepi_api.collection --help`.

A dish has a version in every language, which say the same: `PublicDish` checks that. The database
is where they live; to correct one, export, change the file and import it again. `public` shows
them. See docs/plans/public-collection.md.
"""

import argparse
import base64
import json
import sys
from collections import Counter
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Annotated, Any, Self

from pydantic import (
    Base64Bytes,
    BaseModel,
    StringConstraints,
    TypeAdapter,
    ValidationError,
    model_validator,
)
from pydantic_core import PydanticCustomError
from sqlalchemy import select
from sqlalchemy.orm import Session

from cepi_api import gemini, generation, saving
from cepi_api.db import new_session
from cepi_api.ingredients import WRITE_CONFIG
from cepi_api.language import DEFAULT_LANGUAGE, LANGUAGES, Language
from cepi_api.models import PublicDish as DishRow
from cepi_api.models import Recipe, RecipeImage
from cepi_api.photos import prepare_photo
from cepi_api.recipes import group_lines, nutrition_of
from cepi_api.refusals import Refusal
from cepi_api.saving import RecipeContent

Key = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=100)]


def _facts(content: RecipeContent) -> dict[str, Any]:
    """What doesn't depend on the language."""
    lines = saving.ingredient_rows(content.ingredients)
    headings = [line.group_name for line in lines]
    return {
        "servings": content.servings,
        "times": (content.prep_minutes, content.cook_minutes),
        "meals": content.meals,
        "nutrition": content.nutrition,
        "number of ingredient lines": len(lines),
        "amounts": [(line.amount, line.amount_max, line.unit, line.optional) for line in lines],
        # Where each group starts, and which lines have none.
        "ingredient groups": [
            heading and (i == 0 or heading != headings[i - 1]) for i, heading in enumerate(headings)
        ],
        "number of steps": len(content.instructions),
        "number of notes": len(content.notes),
    }


class PublicDish(BaseModel):
    """One dish, as the files have it."""

    model_config = WRITE_CONFIG

    # Finds the dish when it is imported again; never changes.
    key: Key
    en: RecipeContent
    hr: RecipeContent

    @property
    def versions(self) -> dict[Language, RecipeContent]:
        return {language: getattr(self, language) for language in LANGUAGES}

    @model_validator(mode="after")
    def _check(self) -> Self:
        def refuse(what: str) -> PydanticCustomError:
            return PydanticCustomError("versions", "{key}: {what}", {"key": self.key, "what": what})

        for language, content in self.versions.items():
            if content.language != language:
                raise refuse(f"the '{language}' version says it is in another language")
            if content.nutrition is None or not content.meals:
                raise refuse("nutrition or meals are missing")
        first, *others = (_facts(content) for content in self.versions.values())
        for other in others:
            if different := [what for what in first if first[what] != other[what]]:
                raise refuse(f"the versions differ in {', '.join(different)}")
        return self


Dishes = TypeAdapter(list[PublicDish])


def read_dishes(text: str | bytes) -> list[PublicDish]:
    dishes = Dishes.validate_json(text)
    if twice := [key for key, n in Counter(dish.key for dish in dishes).items() if n > 1]:
        raise ValueError(f"More than once: {', '.join(twice)}")
    return dishes


def _content(recipe: Recipe) -> RecipeContent:
    return RecipeContent.model_validate(
        {
            "language": recipe.language,
            "title": recipe.title,
            "description": recipe.description,
            "servings": recipe.servings,
            "prep_minutes": recipe.prep_minutes,
            "cook_minutes": recipe.cook_minutes,
            "ingredients": [entry.model_dump() for entry in group_lines(recipe.ingredients)],
            "instructions": recipe.instructions,
            "notes": recipe.notes,
            "meals": recipe.meals,
            "nutrition": nutrition_of(recipe),
        }
    )


def export_dishes(db: Session) -> list[PublicDish]:
    dishes: dict[str, dict[str, Any]] = {}
    recipes = select(Recipe).where(Recipe.dish_key.is_not(None)).order_by(Recipe.dish_key)
    for recipe in db.scalars(recipes):
        dish = dishes.setdefault(recipe.dish_key, {"key": recipe.dish_key})
        dish[recipe.language] = _content(recipe)
    return [PublicDish.model_validate(dish) for dish in dishes.values()]


def import_dishes(db: Session, dishes: list[PublicDish]) -> Counter[str]:
    """Adds the dishes, or changes those that are there; all of them or, on an error, none. Counts
    what was "added", "changed" and "unchanged"."""
    there = {dish.key: dish for dish in export_dishes(db)}
    done: Counter[str] = Counter()
    for dish in dishes:
        before = there.get(dish.key)
        if dish == before:
            done["unchanged"] += 1
            continue
        saving.save_public_dish(db, dish.key, dish.versions.values())
        done["changed" if before else "added"] += 1
    db.commit()
    return done


def _there(db: Session, keys: Iterable[str]) -> list[DishRow]:
    """The dishes with these keys, which must all be there."""
    rows = list(db.scalars(select(DishRow).where(DishRow.key.in_(keys)).order_by(DishRow.key)))
    if missing := set(keys) - {row.key for row in rows}:
        raise ValueError(f"Not there: {', '.join(sorted(missing))}. Nothing was changed")
    return rows


def remove_dishes(db: Session, keys: list[str]) -> None:
    """Takes them out for good. Copies that people saved stay theirs."""
    for row in _there(db, keys):
        db.delete(row)
    db.commit()


# --- photos ---------------------------------------------------------------------------------------

# Base64, by the dish's key. A dish has one photo, which all its versions show.
Photos = TypeAdapter(dict[Key, Base64Bytes])

# How many are made at the same time.
_AT_ONCE = 4


def export_photos(db: Session) -> dict[str, bytes]:
    rows = db.execute(
        select(Recipe.dish_key, RecipeImage.data)
        .join(RecipeImage, RecipeImage.recipe_id == Recipe.id)
        .where(Recipe.dish_key.is_not(None), Recipe.language == DEFAULT_LANGUAGE)
        .order_by(Recipe.dish_key)
    )
    return {key: data for key, data in rows}


def import_photos(db: Session, photos: dict[str, bytes]) -> Counter[str]:
    """Photos from `export_photos`, stored as they are, in place of those that are there."""
    _there(db, photos)
    before = export_photos(db)
    done: Counter[str] = Counter()
    for key, photo in photos.items():
        if before.get(key) == photo:
            done["unchanged"] += 1
        else:
            saving.set_dish_photo(db, key, photo)
            done["changed" if key in before else "added"] += 1
    return done


def generate_photos(db: Session, keys: list[str], *, again: bool = False) -> dict[str, str]:
    """Has the image model make a photo of each dish, which costs money; one that has a photo only
    `again`. Says how it went for each. What was made is stored at once."""
    _there(db, keys)
    model = gemini.get_image_model()
    if model is None:
        raise ValueError("Generating photos isn't set up: GEMINI_API_KEY is empty")
    result = {} if again else {key: "has a photo" for key in export_photos(db) if key in keys}
    recipes = select(Recipe).where(Recipe.dish_key.in_(keys), Recipe.language == DEFAULT_LANGUAGE)
    requests = {
        recipe.dish_key: generation.image_request(recipe, "")
        for recipe in db.scalars(recipes)
        if recipe.dish_key not in result
    }
    db.commit()  # no transaction stays open while Google works
    with ThreadPoolExecutor(_AT_ONCE) as pool:
        tries = {pool.submit(model.make_image, text): key for key, text in requests.items()}
        for each in as_completed(tries):
            key = tries[each]
            try:
                saving.set_dish_photo(db, key, prepare_photo(each.result(), max_wait=60))
                result[key] = "made"
            except (gemini.ImageModelError, Refusal) as error:
                result[key] = f"failed: {error}"
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="python -m cepi_api.collection", description="CEPI's public recipes."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="check the dishes on standard input, and change nothing")
    commands.add_parser("import", help="add or change the dishes on standard input")
    commands.add_parser("export", help="write all dishes to standard output")
    remove = commands.add_parser("remove", help="take dishes out for good")
    remove.add_argument("keys", nargs="+", metavar="key")
    generate = commands.add_parser(
        "generate-photos", help="have photos made of these dishes; each costs money"
    )
    generate.add_argument("keys", nargs="+", metavar="key")
    generate.add_argument("--again", action="store_true", help="also in place of a photo")
    commands.add_parser("export-photos", help="write all photos to standard output")
    commands.add_parser("import-photos", help="store the photos on standard input")
    args = parser.parse_args()

    try:
        if args.command in ("check", "import"):
            dishes = read_dishes(sys.stdin.buffer.read())
            if args.command == "check":
                print(f"{len(dishes)} dishes are fine.")
                return
        with new_session() as db:
            match args.command:
                case "import":
                    done = import_dishes(db, dishes)
                    print(", ".join(f"{n} {what}" for what, n in done.items()) or "Nothing to do")
                case "export":
                    found = export_dishes(db)
                    print(Dishes.dump_json(found, indent=1).decode())
                case "remove":
                    remove_dishes(db, args.keys)
                    print(f"{len(set(args.keys))} removed")
                case "generate-photos":
                    results = generate_photos(db, args.keys, again=args.again)
                    for key, result in sorted(results.items()):
                        print(f"{key}: {result}")
                    if any(result.startswith("failed") for result in results.values()):
                        sys.exit("Some photos weren't made.")
                case "export-photos":
                    encoded = {
                        k: base64.b64encode(p).decode() for k, p in export_photos(db).items()
                    }
                    print(json.dumps(encoded, indent=0))
                case "import-photos":
                    done = import_photos(db, Photos.validate_json(sys.stdin.buffer.read()))
                    print(", ".join(f"{n} {what}" for what, n in done.items()) or "Nothing to do")
    except ValidationError as error:
        # Where and what, without the whole recipe.
        for each in error.errors(include_input=False, include_url=False):
            print(f"{'.'.join(map(str, each['loc']))}: {each['msg']}", file=sys.stderr)
        sys.exit("Nothing was changed.")
    except ValueError as error:
        sys.exit(f"{error}.")


if __name__ == "__main__":
    main()
