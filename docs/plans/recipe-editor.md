# Epic: Recipe editor

Status: done
Branch: epic/recipe-editor

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     right before they fast-forward master to this branch) -->

## Goal

Recipes can be read in the app but not added or changed: since the recipe files went, there is no way
in at all. This epic adds the backend that creates, edits and deletes recipes, photo included, which the
CEPI MCP will use as the way in, and a form in the app to correct or delete a recipe by hand. An ingredient becomes a set of fields, and the line the cook
reads is written from them, so new and old recipes scale and add up the same way.

## Scope

**In:**
- Edit and delete a recipe in the app.
- Ingredient lines entered as separate fields, in groups, in any order.
- One photo per recipe: upload, replace, remove.
- The write API, creating included, with its checks and save logic in one place that the MCP can call
  later.
- One-time conversion of the 163 existing ingredient lines to the new fields, reviewed by the user.
- `CLAUDE.md`, the roadmap and the meal skills say that recipes are edited in the app and that adding
  them arrives with the CEPI MCP.

**Out:**
- Adding a recipe in the app: typing one in by hand is too much work, the MCP does it.
- The CEPI MCP (next epic) and generated photos (`recipe-photos` epic).
- Any language model in the app (roadmap: the MCP is the AI).
- Pasting lists or whole recipes: the form is a regular form, filled in field by field. Recipes from a
  chat come in through the MCP.
- Sharing and households, tags, search, translations, nutrition, unit conversions.
- Version history, trash, stored drafts, cropping photos.
- Detecting two edits of the same recipe at once: the last save wins. To be looked at again when the
  MCP can also write.

## Scenarios

1. **Edit.** On a recipe's page the user opens **Edit**, changes an amount, moves a step, replaces the
   photo, saves, and is back on the page with the changes.
2. **Delete.** On a recipe's page the user chooses **Delete**, confirms, and is back in the gallery
   without it.

## Solution

```
Recipe page ◀── writes and scales each line from its fields ── frontend
Form                                                              │ /api
                                                                  ▼
               CEPI MCP (next epic) ──▶ save logic + checks ◀── recipe routes
                                                │
                                                ▼
                                            PostgreSQL
```

### An ingredient line

The fields are the only source; there is no stored text any more.

```json
{ "item": "cucumber", "amount": 1, "unit": "piece", "note": "large, diced", "optional": false }
```

- `item` (required), `amount`, `amount_max`, `unit`, `optional`: as today. Amount and unit are given
  together or not at all; the units stay the same fixed list.
- `note` (new, optional): everything else the cook needs: size, preparation, alternatives, pack weight
  (`large, diced`, `or spaghetti`, `(160 g)`, `to taste`).
- `text` and `quantity` go, from the database, the API and the check.

One function in the frontend writes the line, at any number of servings:

| Fields | Line |
|---|---|
| 1 piece, cucumber, "large, diced" | 1 cucumber, large, diced |
| 200 g, linguine, "or spaghetti" | 200 g linguine, or spaghetti |
| 2 clove, garlic, "minced" | 2 cloves garlic, minced |
| 2–3 tbsp, water, "warm" | 2–3 tbsp water, warm |
| 1 can, canned tuna, "(160 g)" | 1 can tuna (160 g) |
| —, salt and pepper, "to taste" | Salt and pepper, to taste |

- `piece` is not written. Above 1, word units and counted items are plural (`2 cloves`, `3 eggs`); item
  names stay singular in the database.
- Optional lines end in "(optional)".
- Scaling multiplies `amount` and `amount_max` and keeps today's rounding (whole grams and
  millilitres, readable fractions for the rest). The note never scales. Every line with an amount
  scales now, `1 pinch` included.

### Form

One form, for editing, at `/recipes/<slug>/edit`, usable at phone width.

- **Required:** title, servings, prep and cook time (0 is fine), one ingredient, one step.
  **Optional:** description, notes, photo. A recipe without a description shows no empty line on its
  card or page.
- **Ingredients:** each row has amount, unit, item, extra text and optional, and shows the line as the
  cook will read it. The amount takes what people write: `200`, `0.5`, `0,5`, `½`, `1 1/2`, a range
  `2–3` or `2-3`, or nothing. Items the user already has are suggested, so the same thing keeps one
  name. Rows can stand under a group heading ("For the sauce").
- Rows, groups, steps and notes can be added, removed and moved.
- **Problems** show next to the field they are about. A failed save keeps everything typed. If the
  session has ended, the form stays open and says to sign in again in another tab and retry.
- **Leaving** with unsaved changes (Back, a link, closing the tab) asks first.
- **Delete** is on the recipe's page: a dialog names the recipe, then it is gone for good.
- The app has no **New recipe**; an empty gallery says that recipes will come in through Claude.

### API and save logic

- `POST /api/recipes` creates, `PUT /api/recipes/{id}` replaces the whole content,
  `DELETE /api/recipes/{id}` deletes the recipe with its lines and photo.
- `PUT /api/recipes/{id}/image` stores or replaces the photo, `DELETE` removes it.
- `GET /api/ingredient-items`: the distinct item names in the user's recipes, for the suggestions.
- A recipe is written in the shape it is read in, with times as minutes; reading returns the minutes
  next to today's text.
- The backend's check is the authority; its problems name the field, so the form can place them. Text
  lengths and the number of rows have generous upper limits.
- Create, update, delete and "set photo" are functions the routes call; the MCP's tools will call the
  same ones. The field descriptions stay the writing guidance the MCP exposes.

**Slug.** Made from the title when the recipe is created: lowercase, hyphenated, Croatian letters as
plain ones (`đ` → `d`), `-2` added when the owner already has it.
Renaming a recipe keeps its slug, so links stay valid.

### Photos

The backend takes JPEG, PNG or WebP up to 20 MB, turns it upright, shrinks it to at most about 1600 px
on the long side and stores it as JPEG without its hidden data (camera, GPS location). Anything else,
or an image too large to open safely, is refused with a clear message.

The form saves the recipe first, then the photo. If only the photo fails, the recipe is saved, the
form says so, and retrying sends only the photo again.

### Database and conversion

Two migrations, with the conversion between them:

1. The first adds `note` and makes `text` and `quantity` optional. New lines leave them empty; a line
   that still has `text` is an old one, and the app shows that text as it is, unscaled, until it is
   converted.
2. The conversion, a one-time job in a build session with the user: Claude starts from a fresh copy of
   the main database in this environment, fills in `note` for every line (and adjusts the other fields
   where the new line needs it), runs the check, and shows old and new wording side by side. After the
   user approves, it writes the result and empties `text` and `quantity`. Its script stays in the
   session's scratchpad.
3. The second migration removes both columns. It refuses to run while any line still has `text`, so no
   wording can be lost by accident.

At the merge the main database is replaced by a copy of this environment's, as in the last epic, with
the user's go-ahead and after a backup. Until then main has no way to change recipes, so nothing is
lost there. What the user adds or edits here **after** the conversion goes along to main; anything
added before it does not.

## Constraints

- A user can only write their own recipes and photos; someone else's answers 404, like a missing one.
- The session cookie is `SameSite=Lax`, so other sites can't send writes with it; nothing that changes
  data may be a `GET`.
- Recipe content never goes into git: not in tests, migrations, notes or this plan. (The lines in the
  table above are made-up examples.)
- Main's data is only touched at the merge, with the user's go-ahead.
- Earlier decisions that stay: servings is one whole number, free English item names, photos in
  PostgreSQL, spoons stay spoons. Replaced here, from structured-ingredients: "the original text is
  kept, no note field", scaling inside the text, and "Pinch doesn't scale".

## Acceptance criteria

The epic is done when:

- [x] A recipe created through the API, with groups, a range, a fraction, an optional line and a photo,
      shows on its page and in the gallery as entered.
- [x] Editing changes only what was edited; order, groups and photo otherwise stay. Renaming keeps the
      address.
- [x] Deleting asks first, then removes the recipe, its lines and its photo.
- [x] A recipe can be saved with only the required fields; each missing or wrong field is named next
      to it, and nothing typed is lost on a failed save, an ended session included.
- [x] Leaving the form with unsaved changes asks first; without changes it doesn't.
- [x] A photo of several MB is stored upright, small and without location data; a file that isn't an
      image is refused with a message.
- [x] Every line is written and scaled from its fields as in the table (tested).
- [x] No write reaches another user's recipe or photo (tested at the API).
- [x] All existing lines are converted and approved by the user; `text` and `quantity` are gone, and
      the migration that removes them refuses unconverted data (tested).
- [x] The form works at phone width.
- [x] The app has no way to add a recipe; `CLAUDE.md`, the roadmap, `/meal` and `/week` say recipes are
      edited in the app and added through the CEPI MCP once it exists.
- [x] Backend and frontend tests pass.

## Decisions

- 2026-12-21 — Entering an ingredient line? → Separate fields: amount, unit, item, extra text; the app
  writes the line. (Replaces the 2026-12-19 decision against a note field.)
- 2026-12-21 — Pasting? → None. A regular form without extra logic, since recipes will mostly come
  through the MCP. (Replaces the same day's choice to split pasted lists into rows.)
- 2026-12-21 — Deleting? → A confirmation, then permanent. No trash.
- 2026-12-21 — Unsaved changes? → Warn before leaving; no stored drafts.
- 2026-12-21 — Existing lines? → All converted and reviewed; fields become the only source. The main
  database is replaced by the converted copy at the merge.
- 2026-12-21 — Required to save? → Title, servings, prep and cook time, one ingredient, one step.
- 2026-12-21 — Photos? → JPEG, PNG or WebP up to 20 MB, shrunk by the backend, hidden data dropped.
- 2026-12-21 — Renaming a recipe? → Its address (slug) stays.
- 2026-12-21 — Two edits at once? → The last save wins.
- 2026-12-21 — Requirements and tasks T1–T2 → approved.
- 2026-12-21 — Adding recipes in the app? → No, after T1 had built it: typing a recipe in is too much
  work and the MCP will do it. The API keeps creating; the form stays for editing, and so does delete.
  Until the MCP epic no new recipes go in. T2 removes **New recipe**.
- 2026-12-21 — Conversion review → approved by the user, all 163 lines. Second amounts in the extra text
  (an alternative or a hint with its own amount, 2 lines) are dropped, because the note never scales.

## Open questions

## Deferred

## Tasks

### T1 — Recipe form, write API and line fields

- **Status:** done
- **Depends on:** —
- **Goal:** the whole epic in code, except the conversion of the existing lines and the removal of
  their old columns: the first migration, the line's new fields and check, the write API with its save
  functions, slugs and photo processing, the function that writes and scales lines, the form with
  the leave warning, delete, and the docs and skills. Start by copying the main database
  into this environment (it is empty; main is only read), so there are real recipes to look at.
- **Done when:** tests cover the check, create, update, delete, another user's recipe, slugs, photos
  (upright, shrunk, no location data, refused files), writing and scaling lines, and the form's save, errors, ended session and leave warning; in the running app a recipe is
  created, edited and deleted at desktop and phone width; the existing recipes still show.
- **Notes:**
  - **Backend.** `ingredients.py`: the read shape (`IngredientLine`) and the check
    (`NewIngredientLine`, one problem per field). `saving.py`: `RecipeContent` with the writing
    guidance, slugs, and `create_recipe`, `update_recipe`, `delete_recipe`, `set_photo`,
    `remove_photo`; each takes the owner and commits, for the MCP to call. `photos.py`: Pillow (new
    dependency), at most 52 megapixels (17 for what can only be unpacked whole), one at a time. The photo upload's body is the file itself, not a form.
    Migration 0005 adds `note` and makes `text` optional.
  - **Frontend.** `line.ts` replaces `scale.ts`: writes, scales and reads amounts. `recipe-form.ts`
    turns a recipe into form rows and back and places the API's problems; `RecipeForm.tsx` is the
    form. The app now uses React Router's data router, which the leave warning needs; Sign out asks
    too.
  - **Choices.** At the recipe's own servings amounts are not rounded; rounding is only for scaling.
    `1,500` is refused as an amount, since it can mean 1500 or 1.5. Rows left empty are not saved.
    Removing a group's heading keeps its ingredients. Enter in a one-line field doesn't save. Servings
    go up to 100, also in the picker on the recipe's page.
  - **Old lines.** The API still returns `text` for them, no longer `quantity`; every page shows
    `text` as it is. The form shows it as "Until now: …" next to the new line; saving there replaces
    it, so a recipe saved in this environment before T2 loses that wording (main still has it).
  - **For T2.** The recipes, lines and photos here are a copy of main's (15 recipes, 163 lines, all
    with `text`), owned by this environment's own user row: signing in here made a user with another
    id than main's, so a fresh copy has to map the owner or replace the users too. Besides the
    columns, remove `text` from `IngredientLine`, `writeLine`, `oldText` in the form, and their tests;
    `item` can become required in the table and in `IngredientLine`. Items must be singular
    lowercase: `line.ts` makes the plurals.
  - **Checked.** 139 backend and 125 frontend tests. In the running app, with a temporary test user
    (removed again): created, edited and deleted at desktop and phone width; refused photo, then a
    6 MB sideways one with a location (stored upright, 452 kB, no hidden data); ended session; leave
    warning; all existing recipes open on their page and in the form.

### T2 — Convert the lines, remove New recipe

- **Status:** done
- **Depends on:** T1
- **Goal:** two things.
  1. Take adding out of the app: the **New recipe** links, `/recipes/new`, the form's create path and
     its frontend API call, the reserved slug `new`, and what `CLAUDE.md`, the roadmap, `/meal` and
     `/week` say about adding in the app. `POST /api/recipes` and its tests stay, and so do editing and
     deleting.
  2. The conversion as in Solution → Database and conversion: back up and take a fresh copy of main,
     fill in the fields, let the user review old and new wording, write the result, then the second
     migration and the removal of `text` and `quantity` from models, API and frontend.
- **Done when:** nothing in the app or docs offers adding a recipe by hand, and `/recipes/new` shows no
  form; the user has approved the review; every line passes the check and none has old text; the
  migration is tested on converted and unconverted data; the columns are gone and no code mentions
  them; every existing recipe opens in the form and saves unchanged; all tests pass.
- **Notes:**
  - **Adding is gone.** No **New recipe**, no create path in the form or `api.ts`; `/recipes/new` says
    "Recipe not found", since `new` is now a slug like any other. An empty gallery says recipes will
    come in through Claude. `POST /api/recipes` and `create_recipe` stay, with their tests, for the MCP.
  - **Conversion.** The recipes here were still identical to main's, so they served as the fresh copy.
    Only `note` was filled in (122 of 163 lines); items, amounts, units and optional marks are as
    approved in the last epic. Every line passes the check. What the item names merged is no longer
    written out, and the lines of optional groups now all say
    "(optional)"; the user saw both in the review.
  - **Migration 0006** drops `text` and `quantity` and makes `item` required. It refuses while a line
    has either, or has no `item`, and then changes nothing. The downgrade brings the columns back empty.
  - **For the MCP.** A note must not carry an amount that depends on the servings. A pack weight
    (`(160 g)`) is fine: it is per can.
  - **For the merge.** Replace `cepi_main` with a copy of `cepi_recipe_editor` (whole database, users
    included: the owner has another id here) **before** running `/dev-start` in the main checkout.
    In the other order 0006 refuses main's old lines and `/dev-start` fails; nothing is lost, main
    stays at 0004. Afterwards the user signs in again on main. Back up main first, outside this
    worktree: `/dev-start delete` removes `.dev/` here.
  - **Backups** in `.dev/` (git-ignored): `before-T2-cepi_main.dump`,
    `before-T2-cepi_recipe_editor.dump`, `after-T2-cepi_recipe_editor.dump`, and the approved review in
    `conversion-review.md`. Main was only read.
  - **Checked.** 140 backend and 125 frontend tests, Ruff, oxlint, types and build. One form test from
    T1 failed now and then (it checked the focus before React had moved it); it waits now, and 20 full
    runs passed. In a browser, on a temporary copy of this database with the sign-in overridden, all
    15 recipes were opened in the form and saved: no row or photo changed. Scaling and the form were
    looked at at phone width. On a copy of main's data 0006 refused, as it should.

## Review

2026-12-21. All acceptance criteria are met. Approved by the user the same day.

- **Built:** the write API (create, edit, delete, photo) that the MCP will use; editing and deleting in
  the app; ingredient lines that are only fields, written and scaled by the frontend; all existing
  lines converted. Adding in the app was built in T1 and taken out again in T2, as the user decided.
- **Tests:** 140 backend and 125 frontend tests pass, as do Ruff, oxlint and the frontend build. Writes
  to another user's recipes and the migration's refusal of unconverted data are covered there.
- **Data:** 15 recipes, 163 lines and 15 photos, as on main; every line has an item, and amount and unit
  always come together. The user approved the conversion in T2's session.
- **App:** checked on a throwaway copy of this database, using the built frontend and a temporary
  backend with the sign-in overridden: a recipe created through the API reads as entered and scales; a
  3.4 MB sideways photo with a location is stored upright, at most 1600 px and without hidden data; a
  file that isn't an image is refused; all 15 recipes save unchanged through the API; at phone width
  the form edits, renames (same address), warns before leaving, keeps the text when the session has
  ended, and names a missing field; delete asks, then leaves no lines or photo.
- **Not tried:** signing in with Google.
- **Order at the merge:** fast-forward `master`; back up `cepi_main` outside this worktree; replace it
  with a copy of `cepi_recipe_editor`, users included; only then `/dev-start` in the main checkout and
  sign in again; last `/dev-start delete recipe-editor`, which drops this database and the backups in
  `.dev/`.
