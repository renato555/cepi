"""The migrations that change recipes, on databases with recipes from before them."""

import json
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from cepi_api import db
from cepi_api.addresses import CODE_CHARACTERS, CODE_LENGTH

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


def test_0005_keeps_old_lines_and_its_downgrade_writes_a_text_for_new_ones(
    old_database: None, alembic_cfg: Config
) -> None:
    insert_old_recipe("flat", "2", ["1 old cucumber"])
    command.upgrade(alembic_cfg, "0005")
    with db.get_engine().begin() as c:
        c.execute(
            text(
                "INSERT INTO recipe_ingredients"
                " (recipe_id, position, item, amount, amount_max, unit, note)"
                " SELECT id, v.* FROM recipes, (VALUES"
                " (1, 'water', 2, 3, 'tbsp', 'warm'),"
                " (2, 'egg', 1.5, NULL, 'piece', NULL),"
                " (3, 'salt', NULL, NULL, NULL, 'to taste')) AS v"
            )
        )
    assert query("SELECT text, note FROM recipe_ingredients WHERE position = 0") == [
        ("1 old cucumber", None)
    ]

    command.downgrade(alembic_cfg, "0004")

    assert query("SELECT text FROM recipe_ingredients ORDER BY position") == [
        ("1 old cucumber",),
        ("2–3 tbsp water, warm",),
        ("1.5 egg",),
        ("salt, to taste",),
    ]


def test_0006_drops_the_old_wording_once_every_line_is_converted(
    old_database: None, alembic_cfg: Config
) -> None:
    insert_old_recipe("flat", "2", ["1 old cucumber", "Salt"])
    command.upgrade(alembic_cfg, "0005")
    columns = "SELECT * FROM recipe_ingredients ORDER BY position"
    before = query(columns)

    def refuses() -> None:
        with pytest.raises(DBAPIError, match="lines are not converted to fields yet"):
            command.upgrade(alembic_cfg, "0006")
        assert query("SELECT version_num FROM alembic_version") == [("0005",)]

    refuses()
    assert query(columns) == before

    def change(sql: str) -> None:
        with db.get_engine().begin() as c:
            c.execute(text(sql))

    change("UPDATE recipe_ingredients SET item = 'cucumber', note = 'old'")
    change("UPDATE recipe_ingredients SET text = NULL WHERE position = 0")
    refuses()  # one line still has its text
    change("UPDATE recipe_ingredients SET text = NULL, item = NULL WHERE position = 1")
    refuses()  # neither wording nor fields
    change("UPDATE recipe_ingredients SET item = 'salt', note = NULL WHERE position = 1")

    command.upgrade(alembic_cfg, "0006")

    lines = "SELECT position, item, note FROM recipe_ingredients ORDER BY position"
    assert query(lines) == [(0, "cucumber", "old"), (1, "salt", None)]
    gone = (
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'recipe_ingredients'"
        " AND column_name IN ('text', 'quantity')"
    )
    assert query(gone) == []

    command.downgrade(alembic_cfg, "0005")

    assert query(lines) == [(0, "cucumber", "old"), (1, "salt", None)]
    assert query("SELECT DISTINCT text, quantity FROM recipe_ingredients") == [(None, None)]


def test_0008_gives_every_recipe_a_code_and_its_downgrade_a_slug(
    old_database: None, alembic_cfg: Config
) -> None:
    for slug in ("toast", "toast-2", "stew"):
        insert_old_recipe(slug, "2", [])
    command.upgrade(alembic_cfg, "0007")
    ids = "SELECT id FROM recipes ORDER BY id"
    before = query(ids)

    command.upgrade(alembic_cfg, "0008")

    codes = [code for (code,) in query("SELECT code FROM recipes")]
    assert len(set(codes)) == 3
    assert all(re.fullmatch(f"[{CODE_CHARACTERS}]{{{CODE_LENGTH}}}", code) for code in codes)
    assert query(ids) == before

    command.downgrade(alembic_cfg, "0007")

    assert {slug for (slug,) in query("SELECT slug FROM recipes")} == {f"t-{c}" for c in codes}


def test_from_0007_to_0009_recipes_stay_and_generations_outlive_them(
    old_database: None, alembic_cfg: Config
) -> None:
    for slug in ("toast", "stew"):
        insert_old_recipe(slug, "2", [])
    command.upgrade(alembic_cfg, "0007")
    ids = "SELECT id FROM recipes ORDER BY id"
    before = query(ids)

    command.upgrade(alembic_cfg, "0009")

    assert query(ids) == before
    with db.get_engine().begin() as c:
        c.execute(
            text(
                "INSERT INTO photo_generations (id, user_id, recipe_id, status, started_at)"
                " SELECT gen_random_uuid(), owner_id, id, 'done', now() FROM recipes"
            )
        )
        c.execute(text("DELETE FROM recipes WHERE id = :id"), {"id": before[0][0]})
    assert query("SELECT recipe_id FROM photo_generations ORDER BY recipe_id") == [
        before[1],
        (None,),
    ]

    command.downgrade(alembic_cfg, "0007")

    assert query(ids) == before[1:]
    assert query("SELECT to_regclass('photo_generations')::text") == [(None,)]


def test_0010_gives_everyone_a_household_of_their_own_and_leaves_recipes_alone(
    old_database: None, alembic_cfg: Config
) -> None:
    insert_old_recipe("toast", "2", [])
    command.upgrade(alembic_cfg, "0009")
    with db.get_engine().begin() as c:
        c.execute(
            text(
                "INSERT INTO users (id, google_sub, email, preferences)"
                " VALUES (gen_random_uuid(), 'sub-ben', 'ben@example.com', 'Fish')"
            )
        )
    recipes = query("SELECT * FROM recipes")
    people = "SELECT id, google_sub, email, preferences FROM users ORDER BY email"
    before = query(people)

    command.upgrade(alembic_cfg, "0010")

    assert query("SELECT * FROM recipes") == recipes
    assert query(people) == before
    homes = [home for (home,) in query("SELECT household_id FROM users")]
    assert len(set(homes)) == 2
    assert {id for (id,) in query("SELECT id FROM households")} == set(homes)
    with pytest.raises(DBAPIError, match="household_id"), db.get_engine().begin() as c:
        c.execute(text("UPDATE users SET household_id = NULL"))

    command.downgrade(alembic_cfg, "0009")

    assert query("SELECT * FROM recipes") == recipes
    assert query(people) == before
    assert query("SELECT to_regclass('households')::text") == [(None,)]


def test_0011_leaves_recipes_without_nutrition_and_can_be_taken_back(
    old_database: None, alembic_cfg: Config
) -> None:
    insert_old_recipe("toast", "2", [])
    command.upgrade(alembic_cfg, "0010")
    recipes = "SELECT id, title, servings, version, updated_at FROM recipes"
    before = query(recipes)

    command.upgrade(alembic_cfg, "0011")

    assert query(recipes) == before
    nutrition = "SELECT calories, protein, carbs, fat, nutrition_outdated FROM recipes"
    assert query(nutrition) == [(None, None, None, None, False)]
    with pytest.raises(DBAPIError, match="ck_recipes_nutrition"):
        query("UPDATE recipes SET calories = 100")

    command.downgrade(alembic_cfg, "0010")

    assert query(recipes) == before
    assert query("SELECT to_regclass('log_entries')::text") == [(None,)]


def test_0012_gives_every_household_an_empty_pantry(
    old_database: None, alembic_cfg: Config
) -> None:
    insert_old_recipe("toast", "2", [])
    command.upgrade(alembic_cfg, "0011")
    tables = [f"SELECT * FROM {name}" for name in ("users", "households", "recipes")]
    before = [query(table) for table in tables]

    command.upgrade(alembic_cfg, "0012")

    assert query("SELECT * FROM pantry_items") == []
    assert [query(table) for table in tables] == before
    with db.get_engine().begin() as c:
        c.execute(
            text(
                "INSERT INTO pantry_items SELECT id, 'egg', 'low', 'fridge', '', now()"
                " FROM households"
            )
        )

    command.downgrade(alembic_cfg, "0011")

    assert query("SELECT to_regclass('pantry_items')::text") == [(None,)]
    assert [query(table) for table in tables] == before


def test_0013_gives_every_household_an_empty_plan(old_database: None, alembic_cfg: Config) -> None:
    insert_old_recipe("toast", "2", [])
    command.upgrade(alembic_cfg, "0012")
    with db.get_engine().begin() as c:
        c.execute(
            text(
                "INSERT INTO pantry_items SELECT id, 'egg', 'low', 'fridge', '', now()"
                " FROM households"
            )
        )
        c.execute(
            text(
                "INSERT INTO log_entries (id, user_id, day, name, calories)"
                " SELECT gen_random_uuid(), id, '2026-12-22', 'Toast', 200 FROM users"
            )
        )
    names = ("users", "households", "recipes", "pantry_items", "log_entries")
    tables = [f"SELECT * FROM {name}" for name in names]
    before = [query(table) for table in tables]

    command.upgrade(alembic_cfg, "0013")

    assert query("SELECT * FROM planned_meals") == []
    assert [query(table) for table in tables] == before
    meal = (
        "INSERT INTO planned_meals SELECT gen_random_uuid(), id, '2026-12-22', 'dinner', 'Toast',"
        " {}, NULL, {}, false, now(), NULL FROM households"
    )
    with db.get_engine().begin() as c:
        c.execute(text(meal.format("true", "2")))
    with pytest.raises(DBAPIError, match="ck_planned_meals_kind"), db.get_engine().begin() as c:
        c.execute(text(meal.format("false", "2")))

    command.downgrade(alembic_cfg, "0012")

    assert query("SELECT to_regclass('planned_meals')::text") == [(None,)]
    assert [query(table) for table in tables] == before


def test_0014_puts_what_is_low_or_out_on_each_households_list(
    old_database: None, alembic_cfg: Config
) -> None:
    insert_old_recipe("toast", "2", [])
    command.upgrade(alembic_cfg, "0013")
    with db.get_engine().begin() as c:
        c.execute(text("INSERT INTO households (id) VALUES (gen_random_uuid())"))
        for name, state in (("egg", "low"), ("rice", "out"), ("salt", "in stock")):
            c.execute(
                text(
                    "INSERT INTO pantry_items SELECT id, :name, :state, 'fridge', 'n', now()"
                    " FROM households"
                ),
                {"name": name, "state": state},
            )
        c.execute(
            text(
                "INSERT INTO planned_meals SELECT gen_random_uuid(), id, '2026-12-22', NULL,"
                " 'Toast', false, NULL, NULL, false, now(), NULL FROM households"
            )
        )
    names = ("users", "households", "recipes", "pantry_items", "planned_meals")
    tables = [f"SELECT * FROM {name} ORDER BY 1, 2" for name in names]
    before = [query(table) for table in tables]

    command.upgrade(alembic_cfg, "0014")

    assert [query(table) for table in tables] == before
    items = "SELECT name, by_hand, restock, own, note, ticked, version FROM shopping_items"
    for (household,) in query("SELECT id FROM households"):
        assert query(f"{items} WHERE household_id = '{household}' ORDER BY name") == [
            ("egg", False, True, {}, "", False, 1),
            ("rice", False, True, {}, "", False, 1),
        ]
    assert query("SELECT count(*) FROM shopping_items") == [(4,)]
    assert query("SELECT * FROM shopping_meals") == query("SELECT * FROM shopping_choices") == []

    command.downgrade(alembic_cfg, "0013")

    assert query("SELECT to_regclass('shopping_items')::text") == [(None,)]
    assert [query(table) for table in tables] == before


def test_0015_moves_the_pantry_and_the_list_into_the_groceries(
    old_database: None, alembic_cfg: Config
) -> None:
    insert_old_recipe("toast", "2", [])
    command.upgrade(alembic_cfg, "0014")
    with db.get_engine().begin() as c:
        home, other = uuid.uuid4(), uuid.uuid4()
        user, recipe = c.execute(text("SELECT owner_id, id FROM recipes")).one()

        def add(table: str, *rows: dict) -> None:
            for row in rows:
                names = ", ".join(row)
                values = ", ".join(f":{name}" for name in row)
                c.execute(text(f"INSERT INTO {table} ({names}) VALUES ({values})"), row)

        def pantry(name: str, state: str, note: str = "", household=home) -> dict:
            days_ago = datetime(2026, 12, 1, tzinfo=UTC)
            return {
                "household_id": household,
                "name": name,
                "state": state,
                "place": "fridge",
                "note": note,
                "changed_at": days_ago,
            }

        def listed(name: str, own: str = "{}", note: str = "", **more) -> dict:
            row = {"id": uuid.uuid4(), "household_id": home, "name": name, "by_hand": True}
            return row | {"restock": False, "own": own, "note": note, "ticked": False} | more

        add("households", {"id": home}, {"id": other})
        c.execute(text("UPDATE users SET household_id = :id"), {"id": home})
        add(
            "pantry_items",
            pantry("rice", "in stock", "brown"),
            pantry("egg", "in stock", "use soon"),
            pantry("milk", "low", "oat"),
            pantry("salt", "out"),
            pantry("rice", "out", household=other),
        )
        add(
            "shopping_items",
            listed("egg", '{"piece": 6}', "free range", version=4),
            listed("leek", '{"piece": 1, "g": 50.5}', version=2, ticked=True),
            listed("milk", by_hand=False, restock=True, version=1),
            listed("dish soap", version=1),
        )
        meals = [uuid.uuid4() for _ in range(2)]
        for id in meals:
            c.execute(
                text(
                    "INSERT INTO planned_meals (id, household_id, day, title, from_recipe,"
                    " recipe_id, servings, leftovers, created_at) VALUES"
                    " (:id, :home, '2026-12-22', 'Toast', true, :recipe, 2, false, now())"
                ),
                {"id": id, "home": home, "recipe": recipe},
            )
        meal = meals[0]
        add(
            "shopping_meals",
            {"meal_id": meal, "household_id": home, "day": date(2026, 12, 22), "title": "Toast"},
        )

        def needed(name: str, unit: str, needed: float, got: float, left_out: bool) -> dict:
            row = {"meal_id": meal, "name": name, "unit": unit, "optional": False}
            return row | {"needed": needed, "got": got, "left_out": left_out}

        add(
            "shopping_meal_needs",
            needed("leek", "piece", 3, 1, False),
            needed("egg", "piece", 2, 2, False),
            needed("milk", "ml", 200, 0, True),
            needed("dish soap", "", 1, 0, False),
        )
        add(
            "shopping_choices",
            {"household_id": home, "name": "leek", "section": "other", "place": None},
            {"household_id": home, "name": "rice", "section": "bakery", "place": None},
            {"household_id": home, "name": "gone", "section": "other", "place": "fridge"},
        )
        add(
            "recipe_shares",
            {"id": uuid.uuid4(), "recipe_id": recipe, "email": "ben@example.com"},
        )
    kept = ("users", "households", "recipes", "recipe_ingredients")
    tables = [f"SELECT * FROM {name} ORDER BY 1, 2" for name in kept]
    before = [query(table) for table in tables]
    ids = query("SELECT name, id, version FROM shopping_items ORDER BY name")

    command.upgrade(alembic_cfg, "0015")

    assert [query(table) for table in tables] == before
    items = "SELECT name, to_buy, amounts, note, section FROM groceries WHERE household_id = "
    assert query(f"{items} '{home}' ORDER BY name") == [
        ("dish soap", True, {}, "", None),
        ("egg", True, {"piece": 6}, "free range; use soon", None),
        ("leek", True, {"piece": 3, "g": 50.5}, "", "other"),
        ("milk", True, {}, "oat", None),
        ("rice", False, {}, "brown", "bakery"),
        ("salt", True, {}, "", None),
    ]
    assert query(f"{items} '{other}'") == [("rice", True, {}, "", None)]
    # A tick that is still on its way finds its item.
    listed_before = "SELECT name, id, version FROM groceries WHERE name IN "
    names = "('dish soap', 'egg', 'leek', 'milk') ORDER BY name"
    assert query(listed_before + names) == ids
    assert query("SELECT id FROM planned_meals WHERE in_groceries") == [(meal,)]
    assert query("SELECT to_regclass('recipe_shares')::text") == [(None,)]

    command.downgrade(alembic_cfg, "0014")

    assert [query(table) for table in tables] == before
    assert query("SELECT name, own FROM shopping_items WHERE name = 'leek'") == [
        ("leek", {"piece": 3, "g": 50.5})
    ]
    assert query("SELECT name, state FROM pantry_items") == [("rice", "in stock")]
    assert query("SELECT meal_id FROM shopping_meals") == [(meal,)]
    assert query("SELECT * FROM recipe_shares") == []


def test_0016_leaves_recipes_as_they_were_without_meals(
    old_database: None, alembic_cfg: Config
) -> None:
    insert_old_recipe("toast", "2", [])
    command.upgrade(alembic_cfg, "0015")
    before = query("SELECT * FROM recipes")

    command.upgrade(alembic_cfg, "0016")

    assert query("SELECT meals FROM recipes") == [([],)]
    assert [row[:-1] for row in query("SELECT * FROM recipes")] == before

    command.downgrade(alembic_cfg, "0015")

    assert query("SELECT * FROM recipes") == before


def test_0019_keeps_what_is_to_buy_or_just_bought(old_database: None, alembic_cfg: Config) -> None:
    command.upgrade(alembic_cfg, "0018")
    home = uuid.uuid4()
    with db.get_engine().begin() as c:
        c.execute(text("INSERT INTO households (id) VALUES (:id)"), {"id": home})
        for name, to_buy, amounts, bought in (
            ("leek", True, '{"g": 100}', None),
            ("milk", False, "{}", '{"can": 2}'),
            ("rice", False, "{}", None),
        ):
            c.execute(
                text(
                    "INSERT INTO groceries (id, household_id, name, to_buy, amounts, note, version,"
                    " changed_at, bought, bought_at) VALUES (:id, :home, :name, :to_buy, :amounts,"
                    " '', 1, now(), :bought, :bought_at)"
                ),
                {
                    "id": uuid.uuid4(),
                    "home": home,
                    "name": name,
                    "to_buy": to_buy,
                    "amounts": amounts,
                    "bought": bought,
                    "bought_at": bought and datetime.now(UTC),
                },
            )
    items = "SELECT name, to_buy, amounts, bought FROM groceries ORDER BY name"
    kept = [("leek", True, {"g": 100}, None), ("milk", False, {}, {"can": 2})]

    command.upgrade(alembic_cfg, "0019")
    assert query(items) == kept
    command.downgrade(alembic_cfg, "0018")
    assert query(items) == kept
    assert query("SELECT count(*) FROM groceries WHERE changed_at IS NULL") == [(0,)]


def test_0020_keeps_the_chosen_sections(old_database: None, alembic_cfg: Config) -> None:
    command.upgrade(alembic_cfg, "0019")
    home = uuid.uuid4()
    with db.get_engine().begin() as c:
        c.execute(text("INSERT INTO households (id) VALUES (:id)"), {"id": home})
        for name, section, removed in (
            ("candle", "household", None),
            ("candle", "bakery", datetime.now(UTC)),
            ("leek", None, None),
        ):
            c.execute(
                text(
                    "INSERT INTO groceries (id, household_id, name, to_buy, amounts, note, section,"
                    " version, removed_at) VALUES (:id, :home, :name, true, '{}', '', :section, 1,"
                    " :removed)"
                ),
                {
                    "id": uuid.uuid4(),
                    "home": home,
                    "name": name,
                    "section": section,
                    "removed": removed,
                },
            )

    command.upgrade(alembic_cfg, "0020")
    assert query("SELECT household_id, name, section FROM item_sections") == [
        (home, "candle", "household")
    ]
    command.downgrade(alembic_cfg, "0019")
    listed = "SELECT name, section FROM groceries WHERE removed_at IS NULL ORDER BY name"
    assert query(listed) == [("candle", "household"), ("leek", None)]


def test_what_is_ticked_off_starts_the_history(alembic_cfg: Config) -> None:
    household = uuid.uuid4()
    command.downgrade(alembic_cfg, "0021")
    try:
        with db.get_engine().begin() as c:
            c.execute(text("INSERT INTO households (id) VALUES (:id)"), {"id": household})
            for name, to_buy, bought in (("leek", False, '{"piece": 2}'), ("rice", True, None)):
                c.execute(
                    text(
                        "INSERT INTO groceries (id, household_id, name, to_buy, amounts, note,"
                        " version, bought, bought_at) VALUES (:id, :household, :name, :to_buy,"
                        " '{}', '', 1, CAST(:bought AS jsonb), :at)"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "household": household,
                        "name": name,
                        "to_buy": to_buy,
                        "bought": bought,
                        "at": datetime.now(UTC) if bought else None,
                    },
                )
    finally:
        command.upgrade(alembic_cfg, "head")
    with db.get_engine().begin() as c:
        rows = c.execute(text("SELECT name, amounts FROM bought_items")).all()
        c.execute(text("DELETE FROM households WHERE id = :id"), {"id": household})
    assert [tuple(row) for row in rows] == [("leek", {"piece": 2})]


def test_0025_says_that_everything_so_far_is_in_english(
    old_database: None, alembic_cfg: Config
) -> None:
    insert_old_recipe("toast", "2", [])
    command.upgrade(alembic_cfg, "0024")
    tables = ("SELECT * FROM users", "SELECT * FROM recipes")
    before = [query(table) for table in tables]

    command.upgrade(alembic_cfg, "0025")

    for table in ("users", "recipes"):
        assert query(f"SELECT language FROM {table}") == [("en",)]

    command.downgrade(alembic_cfg, "0024")

    assert [query(table) for table in tables] == before


def test_0026_leaves_recipes_to_their_owners_and_its_downgrade_drops_public_dishes(
    old_database: None, alembic_cfg: Config
) -> None:
    for slug in ("toast", "stew"):
        insert_old_recipe(slug, "2", [])
    command.upgrade(alembic_cfg, "0025")
    with db.get_engine().begin() as c:
        # One of them was public.
        c.execute(
            text(
                "UPDATE recipes SET published_at = now()"
                " WHERE id = (SELECT id FROM recipes ORDER BY id LIMIT 1)"
            )
        )
    recipes = "SELECT id, owner_id, title, code, version, updated_at FROM recipes ORDER BY id"
    before = query(recipes)

    command.upgrade(alembic_cfg, "0026")

    assert query(recipes) == before
    assert query("SELECT count(*) FROM public_dishes") == [(0,)]
    with db.get_engine().begin() as c:
        c.execute(text("INSERT INTO public_dishes (key) VALUES ('soup')"))
        c.execute(
            text(
                "INSERT INTO recipes (id, dish_key, code, title, description, servings,"
                " prep_minutes, cook_minutes, instructions)"
                " VALUES (gen_random_uuid(), 'soup', 'sssss2', 'Soup', '', 2, 5, 10, '{Cook}')"
            )
        )

    command.downgrade(alembic_cfg, "0025")

    assert query(recipes) == before
    assert query("SELECT DISTINCT published_at FROM recipes") == [(None,)]
    assert query("SELECT to_regclass('public_dishes')::text") == [(None,)]
