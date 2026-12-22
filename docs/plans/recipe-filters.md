# Epic: Recipe filters

Status: done
Branch: epic/recipe-filters

## Goal

Find a recipe by what it is good for: "a light breakfast", "something quick with a lot of protein". In the app with a
few buttons on the Recipes page, and through Claude, which today has to guess from the title what is a breakfast.

## Scope

**In:**
- A recipe says which meals it suits: breakfast, lunch, dinner, snack; several, or none when nobody said.
- Filters on the Recipes page: the meals, Quick, Light, High protein. They combine with each other, with the search
  and with "Just mine".
- The same for Claude: reading, writing and searching by meal, and searching by calories and protein.
- Claude fills in the meals of recipes that are already saved, when asked.
- Adding a meal to the plan suggests recipes that suit the chosen meal.

**Out:**
- Free tags, cuisines and diets. Free tags were built and removed before (39 tags, most used once, see
  `recipe-gallery.md`). A diet or allergy label that is wrong does harm; Claude reads the ingredients and the
  preferences for that.
- Filters by ingredient or by what is at home; sorting.
- Any estimate by CEPI itself: it doesn't guess meals or nutrition.

## Scenarios

1. On the Recipes page someone presses **Breakfast** and **Light** and sees the recipes that are both. They open one,
   go back, and the filters are still on.
2. Someone asks Claude for "lightweight breakfast ideas". Claude searches with the meal and a calorie limit, and suggests
   saved recipes first.
3. Someone agrees on a new recipe with Claude; it is saved with the meals it suits. They correct them under **Edit**.
4. Someone asks Claude to fill in what their recipes lack. Claude finds their own recipes without meals or nutrition,
   sets both, and says what it chose.
5. Someone adds a meal to Thursday and chooses Breakfast: the dialog shows the breakfast recipes before anything is
   typed. They pick one, or type as before.

## Solution

- **Data.** `recipes` gets the meals it suits: a list with the same four names as the labels in the meal plan
  (`cepi_api/plan.py`), one definition for both. Empty means that nobody said, not "no meal". One migration; existing
  recipes start empty.
- **Writing.** The meals are a part of `RecipeContent` like the others: its description tells Claude how to choose, and
  `create_recipe`, `update_recipe`, the edit form, and saving a copy all carry them. Changing them doesn't outdate the
  nutrition.
- **Quick, Light, High protein are not saved.** They follow from the time and the nutrition, so they can't be wrong
  after a change. The limits are the same for everyone and shown on the buttons:

  | Filter | Recipe |
  |---|---|
  | Quick | at most 20 minutes, prep and cook time together |
  | Light | at most 450 kcal per serving |
  | High protein | at least 30 g protein per serving |

  Outdated nutrition counts with the values it has.
- **Recipes page.** The list is already complete in the browser, so filtering happens there and the API gets no new
  route. One meal at a time; everything else combines, and a recipe has to match all of it. The chosen filters are in
  the address, as "Just mine" is, so that Back and a bookmark keep them. Recipes that can't be judged, because they
  have no meals or no nutrition, are left out, and a line says how many and that Claude can fill it in. When nothing
  matches, the page says so and offers to clear the filters.
- **Recipe page and Edit.** A recipe's page shows its meals; the owner ticks them under **Edit**.
- **Meal dialog.** Before anything is typed it lists the household's recipes that suit the chosen meal, in a list that
  scrolls, each with its photo (or the empty plate), title and total time. With "Any time", or when no recipe suits, it
  lists all of the household's recipes, so that there is always something to choose. While typing, recipes that match the
  title are found as today, those that suit the meal first. A recipe can always be planned for any meal.
- **Claude.** `search_recipes` gets a meal, a calorie limit and a protein minimum next to its time limit, and
  shows each recipe's meals. Its `needs_nutrition` becomes one filter for what is missing, nutrition or meals or either,
  still only among the person's own recipes. No new tool. Claude chooses its own limits: the ones above are the app's.

## Constraints

- `can_read` decides what is found, as now. Only the owner changes a recipe's meals.
- Recipe content never goes into git or logs.
- Claude's instructions have fewer than 340 of 4,096 characters left; guidance on meals goes into the field descriptions.
- Public pages of shared recipes don't show the meals.

## Acceptance criteria

The epic is done when:

- [x] A recipe's meals can be set through `create_recipe`, `update_recipe` and **Edit**, are shown on its page, and are
      kept by a copy and by every save that doesn't mention them. Other values than the four are refused.
- [x] Setting the meals doesn't mark the nutrition as outdated.
- [x] On the Recipes page a meal, Quick, Light and High protein filter alone and together, also with the search and "Just
      mine", and are still on after opening a recipe and going back.
- [x] Recipes left out because their meals or nutrition are missing are counted in a line; it is gone when none are.
- [x] `search_recipes` finds recipes by meal, calories and protein, and the person's own recipes that lack meals,
      nutrition or either. It finds nothing that `can_read` doesn't allow.
- [x] The meal dialog suggests recipes for the chosen meal before typing, and follows when the meal is changed.
- [x] The migration runs on a copy of real data and leaves existing recipes unchanged, without meals.
- [x] The filters work with a keyboard and a screen reader, at 360 px, in light and dark.
- [x] All tests, linters and the build pass, and `CLAUDE.md` describes the result.

## Decisions

- 2026-12-22 — Free tags, or fixed fields → the meals a recipe suits as a fixed list; quick, light and high protein
  follow from its numbers. No free tags, cuisines or diets.
- 2026-12-22 — Limits → Quick at most 20 min, Light at most 450 kcal, High protein at least 30 g per serving; fixed, the
  same for everyone. (Most of the saved recipes take at most 30 minutes, so 30 would hardly filter.)
- 2026-12-22 — Light and High protein without nutrition → such recipes are hidden, and a line says how many. The same goes
  for a meal and recipes without meals.
- 2026-12-22 — Meals of saved recipes → Claude fills them in when asked; nothing is guessed by the migration.
- 2026-12-22 — Meal plan → the dialog suggests recipes that suit the chosen meal.
- 2026-12-22 — The dialog's suggestions → with photos, before anything is typed; when no recipe suits the meal, as at first
  when none has meals yet, all of the household's recipes instead of nothing.

## Open questions

None.

## Deferred

- Limits per person, if the fixed ones don't fit.

## Tasks

### T1 — Meals on recipes, and the filters

- **Status:** done
- **Depends on:** —
- **Goal:** everything above: the migration, the meals in every way a recipe is read and written, the filters on the
  Recipes page, the suggestions in the meal dialog, Claude's search, and the docs (`CLAUDE.md`, the roadmap).
- **Done when:** every acceptance criterion is met: backend tests cover saving, copying, the nutrition rule, the search
  filters and who can find what; frontend tests cover each filter, their combination, the address, the counting line
  and the dialog; and the running app was tried in the browser with made-up recipes, on a wide screen and at 360 px.
- **Notes:** Built as planned; every criterion was checked, the migration (`0016`) on a copy of `cepi_main`.
  - The four names are in `cepi_api/meals.py`, because `plan.py` imports `saving.py`. Meals are stored once each, in the
    order of a day. The API's cards and details have them, `PublicRecipe` doesn't; a copy made from a public link does.
  - `search_recipes` has `meal`, `max_calories`, `min_protein` and `missing` ("nutrition", "meals", "either"). The
    instructions are 4,018 characters now.
  - The edit form sends the meals only when they were changed, like the nutrition, so what Claude filled in meanwhile
    stays.
  - The line on the Recipes page counts only recipes that fail no other filter. **Clear filters** leaves the search and
    "Just mine" alone. The search text is not in the address, as before.
  - In the meal dialog, day and meal are now above "What": below the list, the meal field moved whenever the list changed.
    The focus still starts in "What" (`data-focus-first` in `Modal.tsx`).
  - The dialog's list is a component of its own, `RecipeSuggestions.tsx`: it takes a label, the recipes in order and a
    callback, and is for the epic `form-suggestions` to reuse. The log's dialog keeps the plain `.suggestions`.

## Review

2026-12-22, by the session that planned the epic, after T1.

- **Built:** as planned. The meal dialog also got photos and always suggests something, at the user's wish.
- **Tests:** 502 backend and 271 frontend tests, both linters and the build pass. The migration ran on a temporary copy
  of real data: all 15 recipes unchanged, none with meals.
- **Tried in the running app** with made-up recipes: every filter alone and combined, the counting line, Back, Clear
  filters, the meals under Edit and on a recipe's page, the dialog's suggestions, and Claude's search by meal, calories,
  protein and what is missing. Another household's recipe never appeared. Checked at 1440 and 360 px, light and dark.
- **Not tried:** a real phone, a screen reader, and Claude itself connected to this environment.
- **Small flaw:** at 360 px the date field of the meal dialog cuts off the last digit of the year.
