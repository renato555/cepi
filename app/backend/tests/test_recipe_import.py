"""The recipe import: schema validation, time parsing, upsert by slug, photos and the CLI."""

import json
import uuid
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cepi_api import db
from cepi_api.cli import main
from cepi_api.models import Recipe, RecipeImage, User
from cepi_api.recipe_import import (
    MAX_IMAGE_BYTES,
    OwnerNotFound,
    format_minutes,
    import_recipes,
    parse_minutes,
)

JPEG = b"\xff\xd8\xff\xe0" + b"fake jpeg body"
PNG = b"\x89PNG\r\n\x1a\n" + b"fake png body"

GROUPED_INGREDIENTS = [
    {"group": "For the sauce", "items": ["400ml passata", "2 cloves garlic, minced"]},
    {"group": "To serve", "items": ["Fresh basil"]},
]


def recipe_json(**overrides: Any) -> dict[str, Any]:
    recipe = {
        "title": "Tuna Tomato Pasta",
        "description": "Quick weeknight pasta with tuna and tomatoes.",
        "servings": "2–4",
        "prep_time": "5 min",
        "cook_time": "1 hr 15 min",
        "tags": ["italian", "pasta", "dinner"],
        "ingredients": ["200g pasta", "1 tin tuna"],
        "instructions": ["Boil the pasta.", "Mix in the tuna."],
        "notes": ["Use good olive oil."],
    }
    recipe.update(overrides)
    return {k: v for k, v in recipe.items() if v is not None}


def write_recipe(
    folder: Path, slug: str, recipe: dict[str, Any] | str, image: tuple[str, bytes] | None = None
) -> Path:
    path = folder / slug
    path.mkdir(parents=True, exist_ok=True)
    text = recipe if isinstance(recipe, str) else json.dumps(recipe, ensure_ascii=False)
    (path / "recipe.json").write_text(text, encoding="utf-8")
    if image:
        (path / image[0]).write_bytes(image[1])
    return path


def session() -> Session:
    return db._session_factory()()


def make_user(email: str = "ana@example.com") -> User:
    with session() as s:
        user = User(google_sub=f"sub-{uuid.uuid4()}", email=email, name="Ana")
        s.add(user)
        s.commit()
        return user


def run_import(folder: Path, owner: str = "ana@example.com"):
    with session() as s:
        return import_recipes(s, folder, owner)


def recipes_of(user: User) -> dict[str, Recipe]:
    with session() as s:
        rows = s.scalars(select(Recipe).where(Recipe.owner_id == user.id)).all()
        return {r.slug: r for r in rows}


def image_of(recipe: Recipe) -> RecipeImage | None:
    with session() as s:
        return s.get(RecipeImage, recipe.id)


@pytest.mark.parametrize(
    ("text", "minutes"),
    [
        ("0 min", 0),
        ("45 min", 45),
        ("1 hr", 60),
        ("1 hr 15 min", 75),
        ("2 hrs 5 mins", 125),
        (" 90 minutes ", 90),
    ],
)
def test_parse_minutes(text: str, minutes: int) -> None:
    assert parse_minutes(text) == minutes


@pytest.mark.parametrize("text", ["", "soon", "15", "1:15", "min", "1 day"])
def test_parse_minutes_rejects(text: str) -> None:
    with pytest.raises(ValueError):
        parse_minutes(text)


@pytest.mark.parametrize(
    ("minutes", "text"), [(0, "0 min"), (45, "45 min"), (60, "1 hr"), (75, "1 hr 15 min")]
)
def test_format_minutes(minutes: int, text: str) -> None:
    assert format_minutes(minutes) == text
    assert parse_minutes(text) == minutes


def test_valid_import(tmp_path: Path) -> None:
    user = make_user()
    write_recipe(tmp_path, "tuna-tomato-pasta", recipe_json(), ("image.jpg", JPEG))
    write_recipe(
        tmp_path,
        "shakshuka",
        recipe_json(
            title="Shakshuka",
            prep_time="0 min",
            cook_time="45 min",
            ingredients=GROUPED_INGREDIENTS,
            notes=None,
        ),
    )
    # Translations, exports and the manifest are ignored.
    (tmp_path / "shakshuka" / "recipe.hr.json").write_text("{}", encoding="utf-8")
    (tmp_path / "shakshuka" / "recipe.html").write_text("<html></html>", encoding="utf-8")
    (tmp_path / "manifest.json").write_text("[]", encoding="utf-8")

    result = run_import(tmp_path)

    assert result.created == ["shakshuka", "tuna-tomato-pasta"]
    assert (result.updated, result.unchanged, result.skipped) == ([], [], [])
    recipes = recipes_of(user)
    pasta = recipes["tuna-tomato-pasta"]
    assert pasta.title == "Tuna Tomato Pasta"
    assert pasta.servings == "2–4"
    assert (pasta.prep_minutes, pasta.cook_minutes) == (5, 75)
    assert pasta.ingredients == ["200g pasta", "1 tin tuna"]
    assert pasta.instructions == ["Boil the pasta.", "Mix in the tuna."]
    assert pasta.notes == ["Use good olive oil."]
    image = image_of(pasta)
    assert image is not None
    assert (image.content_type, image.data) == ("image/jpeg", JPEG)

    shakshuka = recipes["shakshuka"]
    assert shakshuka.ingredients == GROUPED_INGREDIENTS  # groups kept exactly
    assert (shakshuka.prep_minutes, shakshuka.cook_minutes) == (0, 45)
    assert shakshuka.notes == []
    assert image_of(shakshuka) is None


def test_png_and_webp_photos(tmp_path: Path) -> None:
    user = make_user()
    webp = b"RIFF\x00\x00\x00\x00WEBPVP8 fake"
    write_recipe(tmp_path, "a", recipe_json(), ("image.png", PNG))
    write_recipe(tmp_path, "b", recipe_json(), ("image.webp", webp))
    run_import(tmp_path)
    recipes = recipes_of(user)
    assert image_of(recipes["a"]).content_type == "image/png"  # type: ignore[union-attr]
    assert image_of(recipes["b"]).content_type == "image/webp"  # type: ignore[union-attr]


def test_reimport_changes_nothing(tmp_path: Path) -> None:
    user = make_user()
    write_recipe(tmp_path, "tuna-tomato-pasta", recipe_json(), ("image.jpg", JPEG))
    write_recipe(tmp_path, "shakshuka", recipe_json(ingredients=GROUPED_INGREDIENTS))
    run_import(tmp_path)
    before = recipes_of(user)
    image_before = image_of(before["tuna-tomato-pasta"])

    result = run_import(tmp_path)

    assert result.created == [] and result.updated == [] and result.skipped == []
    assert result.unchanged == ["shakshuka", "tuna-tomato-pasta"]
    after = recipes_of(user)
    assert {s: (r.id, r.updated_at) for s, r in after.items()} == {
        s: (r.id, r.updated_at) for s, r in before.items()
    }
    assert image_of(after["tuna-tomato-pasta"]).updated_at == image_before.updated_at  # type: ignore[union-attr]
    with session() as s:
        assert s.scalar(select(func.count()).select_from(Recipe)) == 2


def test_changed_recipe_is_updated_in_place(tmp_path: Path) -> None:
    user = make_user()
    write_recipe(tmp_path, "tuna-tomato-pasta", recipe_json())
    run_import(tmp_path)
    before = recipes_of(user)["tuna-tomato-pasta"]

    write_recipe(
        tmp_path, "tuna-tomato-pasta", recipe_json(title="Better Pasta"), ("image.png", PNG)
    )
    result = run_import(tmp_path)

    assert result.updated == ["tuna-tomato-pasta"]
    after = recipes_of(user)["tuna-tomato-pasta"]
    assert after.id == before.id
    assert after.title == "Better Pasta"
    assert after.updated_at > before.updated_at
    assert image_of(after).data == PNG  # type: ignore[union-attr]

    write_recipe(
        tmp_path, "tuna-tomato-pasta", recipe_json(title="Better Pasta"), ("image.png", JPEG)
    )
    assert run_import(tmp_path).updated == ["tuna-tomato-pasta"]
    assert image_of(after).content_type == "image/jpeg"  # type: ignore[union-attr]


def test_invalid_recipes_are_skipped_with_a_reason(tmp_path: Path) -> None:
    user = make_user()
    write_recipe(tmp_path, "good", recipe_json())
    write_recipe(tmp_path, "no-steps", recipe_json(instructions=None))
    write_recipe(tmp_path, "bad-tag", recipe_json(tags=["Not A Tag"]))
    write_recipe(tmp_path, "extra-field", recipe_json(calories=500))
    write_recipe(tmp_path, "broken-json", "{ not json")
    write_recipe(tmp_path, "bad-time", recipe_json(cook_time="a while"))
    write_recipe(tmp_path, "Bad_Folder", recipe_json())
    write_recipe(tmp_path, "not-a-photo", recipe_json(), ("image.jpg", b"GIF89a..."))
    write_recipe(
        tmp_path, "huge-photo", recipe_json(), ("image.jpg", JPEG + b"0" * MAX_IMAGE_BYTES)
    )
    (tmp_path / "empty").mkdir()

    result = run_import(tmp_path)

    assert result.created == ["good"]
    reasons = dict(result.skipped)
    assert set(reasons) == {
        "no-steps",
        "bad-tag",
        "extra-field",
        "broken-json",
        "bad-time",
        "Bad_Folder",
        "not-a-photo",
        "huge-photo",
        "empty",
    }
    assert "'instructions' is a required property" in reasons["no-steps"]
    assert reasons["bad-tag"].startswith("does not match recipe.schema.json: tags/0:")
    assert "'calories' was unexpected" in reasons["extra-field"]
    assert "not valid JSON" in reasons["broken-json"]
    assert "'a while' is not a time" in reasons["bad-time"]
    assert "slug" in reasons["Bad_Folder"]
    assert "not a JPEG, PNG or WebP" in reasons["not-a-photo"]
    assert "more than 5 MB" in reasons["huge-photo"]
    assert reasons["empty"] == "no recipe.json"
    assert list(recipes_of(user)) == ["good"]


def test_unknown_owner_is_refused(tmp_path: Path) -> None:
    make_user()
    write_recipe(tmp_path, "good", recipe_json())
    with pytest.raises(OwnerNotFound, match="must sign in"):
        run_import(tmp_path, owner="nobody@example.com")
    with session() as s:
        assert s.scalar(select(func.count()).select_from(Recipe)) == 0


def test_same_slug_for_two_owners(tmp_path: Path) -> None:
    ana = make_user("ana@example.com")
    ben = make_user("ben@example.com")
    write_recipe(tmp_path, "shakshuka", recipe_json())
    assert run_import(tmp_path, "ana@example.com").created == ["shakshuka"]
    assert run_import(tmp_path, "ben@example.com").created == ["shakshuka"]
    assert recipes_of(ana)["shakshuka"].id != recipes_of(ben)["shakshuka"].id


def test_cli_imports_and_summarises(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    make_user()
    write_recipe(tmp_path, "good", recipe_json(), ("image.jpg", JPEG))

    assert main(["import-recipes", str(tmp_path), "--owner", "ANA@example.com"]) == 0
    out = capsys.readouterr().out
    assert "created    good" in out
    assert "Created 1, updated 0, unchanged 0, skipped 0." in out

    write_recipe(tmp_path, "broken", "{")
    assert main(["import-recipes", str(tmp_path), "--owner", "ana@example.com"]) == 1
    out = capsys.readouterr().out
    assert "skipped    broken: recipe.json is not valid JSON" in out
    assert "Created 0, updated 0, unchanged 1, skipped 1." in out


def test_cli_unknown_owner_and_missing_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["import-recipes", str(tmp_path), "--owner", "nobody@example.com"]) == 1
    assert "must sign in to the app once" in capsys.readouterr().err

    make_user()
    assert main(["import-recipes", str(tmp_path / "missing"), "--owner", "ana@example.com"]) == 1
    assert "is not a folder" in capsys.readouterr().err
