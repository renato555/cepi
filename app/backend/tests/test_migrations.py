"""Migration 0004 on a database with old-format recipes (JSON ingredients, servings as text)."""

import json
import uuid
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from cepi_api import db

OWNER = uuid.uuid4()
MIXED = [
    "Salt to taste",
    {"group": "For the sauce", "items": ["400ml passata", "½ onion"]},
    {"group": "To serve", "items": ["Basil"]},
    "Pepper",
    "Oil",
]


@pytest.fixture
def old_database(alembic_cfg: Config) -> Iterator[None]:
    command.downgrade(alembic_cfg, "0003")
    yield
    with db.get_engine().begin() as c:
        c.execute(text("DELETE FROM users"))  # what a failed upgrade would trip over again
    command.upgrade(alembic_cfg, "head")


def insert_old_recipe(slug: str, servings: str, ingredients: list) -> None:
    with db.get_engine().begin() as c:
        c.execute(
            text(
                "INSERT INTO users (id, google_sub, email) VALUES (:id, 'sub', 'ana@example.com')"
                " ON CONFLICT DO NOTHING"
            ),
            {"id": OWNER},
        )
        c.execute(
            text(
                "INSERT INTO recipes (id, owner_id, slug, title, description, servings,"
                " prep_minutes, cook_minutes, ingredients, instructions)"
                " VALUES (:id, :owner, :slug, 'T', 'D', :servings, 5, 10,"
                " CAST(:ingredients AS jsonb), '{Cook}')"
            ),
            {
                "id": uuid.uuid4(),
                "owner": OWNER,
                "slug": slug,
                "servings": servings,
                "ingredients": json.dumps(ingredients),
            },
        )


def query(sql: str) -> list[tuple]:
    with db.get_engine().begin() as c:
        return [tuple(row) for row in c.execute(text(sql))]


def test_upgrade_moves_every_line_and_downgrade_brings_them_back(
    old_database: None, alembic_cfg: Config
) -> None:
    insert_old_recipe("mixed", "2–4", MIXED)
    insert_old_recipe("flat", "12", ["1 cucumber", "Salt"])

    command.upgrade(alembic_cfg, "0004")

    assert query("SELECT slug, servings FROM recipes ORDER BY slug") == [("flat", 12), ("mixed", 2)]
    lines = query(
        "SELECT slug, position, group_name, text FROM recipe_ingredients"
        " JOIN recipes ON recipes.id = recipe_id ORDER BY slug, position"
    )
    assert lines == [
        ("flat", 0, None, "1 cucumber"),
        ("flat", 1, None, "Salt"),
        ("mixed", 0, None, "Salt to taste"),
        ("mixed", 1, "For the sauce", "400ml passata"),
        ("mixed", 2, "For the sauce", "½ onion"),
        ("mixed", 3, "To serve", "Basil"),
        ("mixed", 4, None, "Pepper"),
        ("mixed", 5, None, "Oil"),
    ]
    assert query(
        "SELECT DISTINCT quantity, item, amount, amount_max, unit, optional FROM recipe_ingredients"
    ) == [(None, None, None, None, None, False)]

    command.downgrade(alembic_cfg, "0003")

    assert query("SELECT slug, servings, ingredients FROM recipes ORDER BY slug") == [
        ("flat", "12", ["1 cucumber", "Salt"]),
        ("mixed", "2", MIXED),
    ]


@pytest.mark.parametrize(
    ("servings", "expected"), [("4", 4), ("1–2", 1), ("2-3", 2), ("10 – 12", 10)]
)
def test_servings_become_the_lower_number(
    old_database: None, alembic_cfg: Config, servings: str, expected: int
) -> None:
    insert_old_recipe("r", servings, ["Salt"])
    command.upgrade(alembic_cfg, "0004")
    assert query("SELECT servings FROM recipes") == [(expected,)]
