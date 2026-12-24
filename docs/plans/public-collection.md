# Epic: CEPI's own public recipes

Status: done
Branch: epic/public-collection

## Goal

Public recipes show new people what is possible. They become a collection of CEPI's own, in English and in Croatian,
and everyone sees each dish once, in the language of their app.

## Scope

**In:**
- Public dishes that belong to nobody, each with an English and a Croatian version
- A command to add, correct, take out and export them
- Publishing in the Share dialog and `RECIPE_PUBLISHERS` go away

**Out:**
- Two languages for people's own recipes
- Editing public recipes in the app

## Scenarios

1. Someone with the app in Croatian opens Public: every dish is there once, in Croatian. They switch to English, and the
   same dishes are in English.
2. Someone gets the address of a public recipe from a person who reads the other language, and reads it in theirs.
3. They save a copy: it is their own recipe, in the language they read it in.
4. Who runs CEPI exports the collection, corrects a dish in both languages and imports it again. Its address stays.

## Solution

- `public_dishes`: `key` (a readable name that never changes, such as `shakshuka`) and `published_at`.
- `recipes.dish_key` points there and `owner_id` may be empty. A constraint: a recipe has exactly one of the two. A dish
  has one recipe per language. `recipes.published_at` goes away; what was public becomes an ordinary recipe of its owner.
- `can_read` compares owners, so a public recipe is in nobody's list, search or MCP.
- `cepi_api/public.py` reads: always the version in `users.language`, whichever version's code is in the address. Newest
  first; those published together are mixed in an order that stays the same.
- `cepi_api/collection.py` is the command: `check`, `import`, `remove`, `export`. It reads and writes JSON, a list of
  `{key, en, hr}` with a `RecipeContent` each. An import is all or nothing, updates dishes that are there and leaves out
  nobody: only `remove` takes one out. The database is the source, not a file: export, correct, import.
- The check refuses a dish whose versions differ in servings, times, meals, nutrition, number of steps or notes, or in
  a line's amount, unit, group or being optional. So only the words differ.

- A dish has one photo, stored with each version. `generate-photos` makes them for the dishes that are named, outside
  people's monthly quota; `export-photos` and `import-photos` bring them to another CEPI, so each is paid for once.

## Constraints

- Recipe content stays out of git, public recipes included.
- Visitors don't see public recipes, as before.

## Acceptance criteria

- [x] In English and in Croatian, Public shows each dish once, in that language
- [x] An address of the other version opens the reader's, and a copy is in their language
- [x] Public recipes are in nobody's own list, groceries or MCP search
- [x] Importing again changes nothing; a dish with versions that don't match is refused
- [x] The Share dialog offers only the link
- [x] The migration keeps everyone's recipes

## Decisions

- 2026-12-24 — Who owns public recipes → CEPI, nobody's account
- 2026-12-24 — Which language → the app's setting; the other version isn't shown

## Tasks

### T1 — The collection

- **Status:** done
- **Depends on:** —
- **Goal:** all of the above.
- **Done when:** the acceptance criteria hold in the environment.
