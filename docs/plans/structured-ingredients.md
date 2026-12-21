# Epic: Structured ingredients

Status: done
Branch: epic/structured-ingredients

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     right before they fast-forward master to this branch) -->

## Goal

Ingredients are free text today (`"200g linguine or spaghetti"`), so CEPI can't add up amounts,
scale a recipe or match products. Give every ingredient line machine-readable fields (item, amount,
unit) and servings a number, so later epics can build shopping lists, store matching and nutrition
on top. What the user reads stays as written. Recipes now live only in the database: the recipe
files, their schema and the import go.

## Scope

**In:**
- Structured fields on every ingredient line, next to its original text, in the database and API.
- Servings as a whole number.
- The backend's models define a recipe; a backend check validates an ingredient line (used by the
  conversion now, by the MCP's save later).
- Scaling on the recipe detail page.
- One-time conversion of the 15 recipes in this environment's database (163 lines), reviewed by the
  user; at the merge the main database is replaced by a copy of this one.
- Removing the file-based recipe storage: `recipes/` (schema included), `import-recipes` (and the
  `cepi` command if nothing else is left in it), `recipe_viewer.py`, and the skills that store or
  render recipe files: `/save-recipe`, `/from-memory`, `/create-image`, `/recipe-to-html`,
  `/show-recipes`. Tags and translation files go with them.
- `/meal`, `/week`, `/shopping-list`, `/market-check` keep working from the conversation, without
  recipe files; `CLAUDE.md` describes the new state.

**Out:**
- Any way to add or edit recipes (the CEPI MCP epic brings a save tool that writes these lines;
  until then no new recipes go in).
- Bringing back the removed skills (they return MCP-backed in the MCP epic).
- Shopping lists from the app, adding up a week's ingredients (later epic; this makes it possible).
- Store product matching, prices, nutrition.
- Unit conversions (cups ↔ grams, spoons ↔ ml).
- A shared list of canonical ingredients (comes with store matching).
- Translations.

## Scenarios

1. The recipes in this environment's database are converted once: Claude fills in the fields and
   servings, the user reviews the unsure lines, the item names and the servings that were ranges.
2. On a recipe's detail page the user picks a number of servings and the amounts scale.
3. After approval, the main database is replaced by a copy of this environment's, and the old recipe
   files in the main checkout are deleted.

## Solution

### An ingredient line

The line keeps its original text for display and adds fields for machines:

```json
{ "text": "2–3 tbsp warm water (to loosen the sauce)", "quantity": "2–3 tbsp",
  "item": "water", "amount": 2, "amount_max": 3, "unit": "tbsp", "optional": false }
```

- `text`: the line as the cook reads it. Shown in the app.
- `quantity`: the part of `text` that holds the amount, exactly as written (`200–250g`, `½`,
  `1 can`). Present exactly when `amount` is; must occur in `text`. Scaling multiplies the numbers
  inside it and leaves the rest of the line alone, so `cut into 2–3cm cubes` never scales. An amount
  in words only (`Pinch`, `Small handful`) counts as 1 and has no number to scale.
- `item`: what you buy, as a lowercase English name (`cucumber`, `canned tuna`, `chicken breast`).
  The key for adding up amounts and, later, for products and nutrition. Free names, no shared list
  yet; the conversion shows the user every distinct name, so near-duplicates get merged.
- `amount` / `amount_max`: numbers; `amount_max` only for ranges (`200–250g`). Both absent when the
  line has no amount (`Salt and pepper to taste`, `Fresh parsley, to serve`): "you need some".
- `unit`: from a fixed list (`g`, `ml`, `tsp`, `tbsp`, `cup`, `piece`, `clove`, `can`, `sheet`,
  `handful`, `pinch`, `bunch`; the implementer may add one if a recipe needs it); `kg`/`l`/`dl` become
  `g`/`ml`, spoons stay spoons. Absent when there is no amount. Amounts add up only when item and
  unit match.
- `optional`: true for "(optional)" lines and optional groups.

Edge cases in the current recipes: fractions (`½`, `0.5`), alternatives (`… or spaghetti`,
`… or 1 cup tomato sauce`: the first option is the item), sizes (`1 large cucumber`: 1 piece),
weight in brackets (`1 can tuna (160g)`), brand notes (`ŠPINAT O'PLANT 400g`), two items on one line
(`Salt and pepper to taste`, `Juice and zest of ½ lemon`). Whatever has no field stays in `text`.
Ingredient groups ("For the sauce") stay.

The backend has one check for a line (the rules above: `quantity` inside `text`, known unit,
`amount_max` ≥ `amount`, fields present together). The conversion uses it now; the MCP's save tool
will use it later. The API models carry the old schema's writing guidance in their field
descriptions, so the MCP can expose it.

### Servings

`servings` becomes a whole number: how many the amounts feed as written. The three ranges (`2–4`,
`2–3`, `1–2`) are resolved with the user during conversion.

### Database

Ingredients move from the `recipes.ingredients` JSONB column into a `recipe_ingredients` table, one
row per line (recipe, position, group, text, quantity, item, amount, amount_max, unit, optional), so
"recipes with chicken" or a week's shopping list is a plain query. `recipes.servings` becomes an
integer.

The migration moves every existing line into `recipe_ingredients` with only `text` and sets
servings to the lower number of a range. Only `text` is required in the table: a line without
fields still shows, it just doesn't scale.

### API and scaling

`GET /api/recipes/{slug}` returns each line with its fields (groups as before) and servings as a
number. On the detail page the user picks a number of servings (starts at the recipe's, not saved).
Each line with a `quantity` shows its text with the numbers in that part multiplied by
`wanted / servings`, rounded to something readable (fractions for spoons and pieces, whole numbers
for grams and millilitres). Lines without an amount stay as written, and so do lines whose
`quantity` has no number in it (`Pinch`, `Small handful`): they read the same at any servings.
Scaling is done in the frontend.

### Conversion

A one-time job in a build session in this environment, with the user: Claude reads the lines from
this environment's database, fills in the fields and servings, checks every line with the backend
check, shows the user what to review (unsure lines, distinct `item` names, the three servings), and
writes the result back. Its script lives in the session's scratchpad and is not committed: recipe
content never goes into git.

At the merge the main database (`cepi_main`) is replaced by a copy of this environment's
(`cepi_structured_ingredients`): same 15 recipes and same user, and nothing new can be saved in
between. Then the old recipe folders in the main checkout are deleted. Both steps are part of the
hand-over, done with the user's go-ahead.

## Constraints

- Recipe content (titles, lines, photos) never goes into git: not in migrations, tests or the plan.
- The migration must keep existing dev data readable; there is no production database yet.
- Removing skills and files must leave no dangling references (`CLAUDE.md`, other skills,
  `.gitignore`).

## Acceptance criteria

The epic is done when:

- [x] The migration upgrades a database holding old-format recipes: every line keeps its text in
      `recipe_ingredients`, servings is a whole number, and the app still shows every recipe.
- [x] The backend line check accepts valid lines and rejects each broken rule (tested).
- [x] `GET /api/recipes/{slug}` returns lines with their fields and servings as a number.
- [x] On the detail page, changing servings scales every line that has a number in its `quantity`
      (numbers inside it only) and leaves the rest as written, including a `quantity` without a
      number (`Pinch`).
- [x] All 15 recipes in this environment's database have fields on every line and a whole-number
      servings, reviewed by the user.
- [x] `recipes/`, `import-recipes`, `recipe_viewer.py`, `/save-recipe`, `/from-memory`,
      `/create-image`, `/recipe-to-html` and `/show-recipes` are gone; no file mentions them,
      tags or translation files; `CLAUDE.md` describes recipes as living in the database.
- [x] Backend and frontend tests pass.

## Decisions

- 2026-12-19 — Scaled lines? → Scale the numbers inside the original text (marked by `quantity`);
  no `prep`/`note` fields.
- 2026-12-19 — Servings? → One whole number; ranges resolved by the user during conversion. No
  separate yield.
- 2026-12-19 — Item names? → Free English names now; a shared ingredient list comes with store
  matching.
- 2026-12-19 — Translation files? → Dropped.
- 2026-12-19 — Units? → Spoons stay `tsp`/`tbsp`; only metric units are normalised (kg → g, l → ml).
- 2026-12-19 — Old viewer? → Removed (`recipe_viewer.py`, `/show-recipes`, `manifest.json`).
- 2026-12-19 — Tags? → Removed.
- 2026-12-19 — Convert files or database? → The database; the recipe files can be deleted.
- 2026-12-20 — Recipe files and import? → Not needed: recipes live only in the database. `recipes/`
  and `import-recipes` are deleted. (Replaces the 2026-12-19 plan for an export command and for
  saving skills that import.)
- 2026-12-20 — Way in until the MCP? → None; saving pauses until the CEPI MCP epic.
- 2026-12-20 — File-based skills? → Removed (`/save-recipe`, `/from-memory`, `/create-image`,
  `/recipe-to-html`); they return MCP-backed. `/meal`, `/week`, `/shopping-list`, `/market-check`
  stay and work from the conversation.
- 2026-12-20 — What defines a recipe? → The backend models; `recipe.schema.json` is deleted, its
  guidance moves into the API models' field descriptions.
- 2026-12-20 — Getting the conversion to main? → Replace `cepi_main` with a copy of this
  environment's database at the merge.

- 2026-12-21 — Requirements and tasks T1–T4 → approved.
- 2026-12-21 — Near-duplicate item names? → Merged under one name when it is the same purchase
  (spelling, brand, variant); different products stay apart. "Salt and pepper" is one item.
- 2026-12-21 — Amounts without a digit (`Pinch`, `Small handful`)? → Stored as 1 of the unit; the
  text does not change when scaled.
- 2026-12-21 — Conversion review → approved by the user, including the three servings.

## Open questions

## Deferred

## Tasks

### T1 — Remove file-based recipe storage

- **Status:** done
- **Depends on:** —
- **Goal:** recipes stop existing as files. Delete `recipes/` (schema included) and its `.gitignore`
  lines, `import-recipes` with its module and tests (and the `cepi` command if nothing is left),
  `recipe_viewer.py`, and the skills `/save-recipe`, `/from-memory`, `/create-image`,
  `/recipe-to-html`, `/show-recipes`. `/meal`, `/week`, `/shopping-list`, `/market-check` no longer
  point at recipe files or removed skills. `CLAUDE.md` says recipes live in the database and arrive
  with the CEPI MCP; no mention of tags or translation files. Helpers the API still needs (e.g.
  minute formatting) move out of the import module. Backend tests that used the import create
  recipes directly instead.
- **Done when:** `grep` finds no reference to the removed files, skills, `import-recipes`,
  `recipe.schema.json`, tags or translation files outside `docs/plans/`; backend and frontend tests
  pass; the app still shows all 15 recipes.
- **Notes:**
  - **Built.** Everything in the goal is deleted, plus the `cepi` command (nothing was left in it)
    and the backend's `jsonschema` dependency. `format_minutes` moved to `cepi_api/recipes.py`, its
    only user; `parse_minutes` and the photo checks went with the import. No migration, API
    unchanged. `/nanobanana` stays, and with it Pillow and google-genai in the root `pyproject.toml`.
  - **Skills.** `/meal` lists the parts of a recipe itself and says it can't be saved yet; `/week`
    lost its save step; `/shopping-list` and `/market-check` take recipes from the conversation or
    pasted in.
  - **For T2.** The old schema's writing guidance is in git:
    `git show 06d95f5:recipes/recipe.schema.json`. Tests create recipes with `make_recipe` in
    `tests/test_recipes_api.py`. A new table must be added to the `TRUNCATE` in `tests/conftest.py`.
  - **For the merge.** `.gitignore` no longer hides `recipes/`, so once `master` has this commit the
    recipe folders in the main checkout show as untracked: delete them before any `git add` there.
  - **Checked.** 53 backend and 26 frontend tests pass; `grep` is clean (only the store MCPs'
    lockfiles still name `jsonschema`, for their own use). Against this environment's database the
    API returns 15 recipes, 163 lines and 15 photos. That ran in-process with the sign-in
    overridden; the signed-in pages were not looked at in a browser.

### T2 — Structured lines in the database and API

- **Status:** done
- **Depends on:** T1
- **Goal:** the `recipe_ingredients` table and integer servings, as in Solution → Database: the
  migration moves every existing line in with only `text` and sets servings to the lower number of a
  range. The backend line check (Solution → An ingredient line), with the old schema's writing
  guidance in the API models' field descriptions. `GET /api/recipes/{slug}` and the gallery return
  the new shape; the frontend shows `text` and numeric servings, looking as before.
- **Done when:** tests cover the migration on old-format data, every rule of the line check, and the
  API shape; `/dev-start` applies the migration here and the app shows all 15 recipes as before.
- **Notes:**
  - **Built.** Migration `0004`; `RecipeIngredient` in `models.py` (key `recipe_id` + `position`,
    from 0 across the recipe; the group is the `group_name` column, since `group` is an SQL keyword);
    `cepi_api/ingredients.py` with the line models. The downgrade restores the old format but drops
    the structured fields.
  - **The check** is `NewIngredientLine.model_validate({...})`; it raises a `ValidationError` naming
    each problem. Beyond the listed rules it requires `item` (lowercase), an `amount` above 0, a
    `unit` whenever there is an `amount` (countable things are `piece`), and no unknown fields.
    `IngredientLine`, which the API returns, is lenient so text-only lines still show.
  - **API.** An entry is a line object or `{group, items: [line]}`. Fields a line doesn't have are
    left out, not null; `text` and `optional` are always there. `api.ts` has the matching types.
  - **For T3.** Assigning a new list to `recipe.ingredients` replaces the lines and numbers them. A
    new unit goes in `Unit` in `ingredients.py`; no migration needed. This database had three
    servings ranges (`1–2`, `2–3`, `2–4`), not five; they are now 1, 2 and 2. The old value per
    recipe id is in `.dev/servings-before.txt`, the whole database before the migration in
    `.dev/before-0004.dump` (both git-ignored).
  - **For T4.** `quantity` is not checked to occur only once in `text`; the amount is normally its
    first occurrence.
  - **Checked.** 95 backend and 26 frontend tests pass. The migration ran on a copy of the real data
    in the test database (up and down, lossless), then here: all 163 lines and their groups are
    identical through the API, 15 recipes and 15 photos. The gallery and one recipe were looked at in
    a browser on a temporary server with the sign-in overridden, not through a Google sign-in.

### T3 — Convert the recipes

- **Status:** done
- **Depends on:** T2
- **Goal:** the one-time conversion in this environment's database (Solution → Conversion). Claude
  fills in every line and the servings, checks each line with the backend check, and asks the user
  to review the unsure lines, the distinct `item` names and the three servings that were ranges
  before writing. The script stays in the session's scratchpad; only these Notes (no recipe content)
  are committed.
- **Done when:** a query shows every line with an `item`, a `quantity` on every line that has an
  amount, every line passing the check, whole-number servings on all 15 recipes, and the user has
  approved the review.
- **Notes:**
  - **Done.** All 163 lines have their fields and the three servings are set, as the user approved.
    141 lines have an amount (11 of them ranges), 22 have none, 19 are optional; there are 78
    distinct items. No unit was added and no code changed.
  - **Item naming** (for the MCP's save tool): "fresh" is dropped, "frozen" and "canned" stay;
    counted things are singular, the rest keep their usual form; a head of something is 1 `piece`;
    a can with its weight in brackets is 1 `can`; juice by the spoon is its own item, juice of a
    whole fruit is the fruit.
  - **For T4.** Numbers in `quantity` come as `200`, `0.5`, `½`, `1½` and ranges with an en dash
    (`2–3`). `quantity` may be just the number (`1` in `1 large cucumber`) or include the unit. The
    first occurrence in `text` is always the right one, but some lines repeat the same amount in
    brackets: replace only the first. 6 lines have a `quantity` without a number. One line has an
    alternative with its own amount outside `quantity`; it stays as written, as agreed.
  - **Checked.** Queries: every line has an `item`; `quantity`, `amount` and `unit` are always
    together; every line read back from the database passes the check; servings are whole numbers on
    all 15 recipes. Texts, groups, the other recipe fields and the 15 photos are identical to before.
    The app was not looked at in a browser. The database before the conversion is in
    `.dev/before-T3.dump` and the approved review in `.dev/conversion-review.md` (both git-ignored).

### T4 — Scale servings on the detail page

- **Status:** done
- **Depends on:** T2 (T3 to try it on real data)
- **Goal:** a servings picker on the detail page that scales the numbers inside each line's
  `quantity`, with readable rounding (Solution → API and scaling); lines without an amount, or with
  no number in their `quantity`, unchanged.
- **Done when:** frontend tests cover ranges, fractions, a line with numbers outside `quantity`
  (`cut into 2–3cm cubes`), a `quantity` without a number (`Pinch`, unchanged) and a line without
  fields; on a converted recipe in the running app, doubling servings doubles the amounts.
- **Notes:**
  - **Built.** `scaleLine` in `app/frontend/src/scale.ts` and a −/+ picker under the Ingredients
    heading (1 to 50 servings, with a Reset once changed). "Servings" at the top of the page keeps
    showing the recipe's own number. No backend change, no new dependency.
  - **Rounding.** Grams and millilitres go to whole numbers, everything else to the nearest ¼, ⅓, ½,
    ⅔ or ¾ (⅛ for very small amounts); nothing rounds down to 0. At the recipe's own servings the
    text is exactly as written; otherwise decimals such as `0.5` come out as fractions. A line written
    in kg, l or dl keeps decimals in that unit (no recipe has one yet).
  - **For the review.** Only the numbers change, as planned, so nouns don't follow them: `1 clove`
    doubled reads `2 clove`, `2 cloves` halved reads `1 cloves`. Amounts mentioned in the steps
    (three recipes have some, e.g. spoons of oil) and in brackets on a line don't scale either.
  - **Checked.** 45 frontend tests, lint and build pass. All 163 real lines were scaled to ⅓, ½, 1½,
    2, 2½ and 4 times: only the `quantity` part ever changes, and the results at ⅓ to 2 times were
    read through. The 28 lines that stay the same are the 22 without an amount and the 6 without a
    number. The picker was tried on two converted recipes at desktop and phone width, on a temporary
    server with the sign-in overridden, not through a Google sign-in.

## Review

2026-12-21. All acceptance criteria are met.

- **Built:** recipes live only in the database; ingredient lines have structured fields in
  `recipe_ingredients`, with a backend check; servings are whole numbers; all 15 recipes are
  converted; the detail page has a servings picker.
- **Tests:** 95 backend and 45 frontend tests pass, as do Ruff, oxlint and the frontend build.
- **Data:** 163 lines, all with an `item`; 141 with an amount, all with `quantity` and `unit`. Texts
  and groups match the backup from before the conversion.
- **App:** the gallery (15 cards with photos) and two recipes at double servings were checked in a
  browser, using the built frontend and a temporary backend with the sign-in overridden. Signing in
  with Google was not tried.
- **Known limits, as planned:** nouns don't follow the number (`2 clove`); amounts in the steps and in
  brackets don't scale.
- **Order at the merge:** fast-forward `master`; replace `cepi_main` with a copy of this
  environment's database; delete the old recipe folders in the main checkout; only then
  `/dev-start delete`, which drops this database and the backups in `.dev/`.
