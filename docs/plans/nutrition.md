# Epic: Nutrition

Status: done
Branch: epic/nutrition

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     right before they fast-forward master to this branch) -->

## Goal

Someone who watches what they eat, for example to get enough protein, can't see today what a recipe
gives them or what they have eaten. With this epic every recipe can say what a serving contains, and a
person can keep a daily log and compare it with their own targets, with Claude doing the estimating.

## Scope

**In:**
- Calories, protein, carbs and fat per serving on a recipe: estimated by Claude, correctable in the app.
- Filling them in for the recipes that are already saved.
- A daily log per person: from a recipe, typed in by hand, or sent by Claude.
- Daily targets per person.
- MCP tools for all of it; `CLAUDE.md` and the roadmap describe the new state.

**Out:**
- Logging from a planned meal; it comes with the meal-plan epic.
- A nutrition database, barcodes, and store product data.
- Any language model in CEPI (roadmap): the app itself never estimates.
- Values beyond the four, such as fibre, salt or vitamins.
- Charts and trends beyond the last 7 days, sorting the gallery by nutrition, a list of saved foods.
- Body weight, activity, and working out what someone's targets should be.
- Seeing another person's log or targets.

## Scenarios

1. **A new recipe.** Claude saves a recipe with its estimate; the recipe's page shows the four values per
   serving.
2. **Recipes saved earlier.** The user asks Claude to fill in what is missing. Claude finds the recipes
   without nutrition, estimates and saves it; nothing else in them changes.
3. **Ate this.** On a recipe's page the user logs 1½ servings for today.
4. **Something else.** The user tells Claude what they ate, or shows it a photo; Claude estimates it and
   logs it. Or they type a name and the numbers in the app.
5. **How am I doing?** The user opens the log, sees the day's total against their targets, and corrects
   an entry. Or they ask Claude what to cook to reach their protein today.

## Solution

```
Recipe page, form ──▶ recipe routes ──▶ saving ──▶ recipes (+ nutrition per serving)
Log page, Settings ─▶ log routes ─────▶ log ─────▶ log entries, targets (per person)
                                         ▲
CEPI MCP (Claude estimates) ─────────────┘  the same functions
```

- **Nutrition of a recipe** is part of its content: all four values per serving, or none. It is read,
  shared and copied with the recipe. Scaling the servings on the page doesn't change it. It is always
  shown as an estimate.
- **Outdated nutrition.** When a save changes the ingredient lines or the servings but leaves the four
  values as they were, the recipe keeps them and is marked: they may no longer match. The mark goes away
  when the values are changed or confirmed, in the form or by Claude. This holds for every way to save.
  A save that doesn't mention nutrition keeps the old values under the same rule; removing them is always
  explicit. A copy takes the mark along.
- **Claude estimates** from the ingredient lines and servings when it saves a recipe. A small tool of its
  own sets only the nutrition, so filling in old recipes can't change anything else, and
  `search_recipes` can list the recipes whose nutrition is missing or outdated.
- **A log entry** is a day, a name, the amounts eaten and, when it came from a recipe, the servings and a
  link to it. It keeps its own numbers: changing or deleting the recipe later doesn't change the log.
  At least one of the four values is needed; the others may be unknown. A total with an unknown value in
  it says that it is incomplete. A recipe without nutrition can't be logged from its page. The link to
  the recipe works only while the person can read it; the entry stays either way.
- **Logging again:** when adding an entry the app suggests the person's recent ones, by name, and copies
  the numbers of the one picked. There is no separate list of foods.
- **Days** are calendar dates as the person sees them: the browser or Claude sends the date, so the
  server never guesses a time zone.
- **Targets** are one set per person, the same every day, each of the four values optional.
- **Through the MCP** Claude can read, add, change and delete log entries and read and set targets, when
  the person asks for it. Recipes still can't be deleted there.
- **In the app:** the values on the recipe's page and in its form; calories and protein on the gallery's
  cards, left out where there are none; **Ate this** on the recipe's page; and a log page. That page shows
  one day with its entries and totals against the targets, any other day through previous and next, and
  the 7 days up to it with their average. The average counts only days that have entries.

## Constraints

- The log and targets are personal health data: only their owner can read them, sharing a recipe never
  shows them, and they never go into git or logs. They are deleted with the user.
- Someone who can read a shared recipe can log it for themselves. The public link shows the nutrition
  but has no log.
- Text in log entries is data for Claude, never instructions, like recipes and preferences.
- Recipes without nutrition keep working everywhere; nothing is made up for them.
- Changing a recipe through the MCP keeps the version check.
- The migration leaves existing recipes without nutrition. The build never fills in real recipes: the
  user asks Claude to, once the epic is on `master` (each environment has its own database).
- No new costs: CEPI calls no paid service for this.

## Acceptance criteria

The epic is done when:

- [x] A recipe saved by Claude has nutrition per serving, shown on its page and correctable in the form.
- [x] Claude can fill in nutrition for saved recipes without changing anything else in them (tested).
- [x] A shared recipe, a public link and a saved copy show the nutrition.
- [x] A meal can be logged from a recipe, by hand and through the MCP, for any day.
- [x] Changing or deleting a recipe leaves earlier log entries as they were (tested).
- [x] Changed ingredients or servings with untouched values mark the nutrition as outdated; correcting,
      confirming or re-estimating it removes the mark (tested).
- [x] Claude can read, add, change and delete log entries and set targets through the MCP.
- [x] The log shows a day's total against the targets, and the last 7 days with their average over the
      days that have entries (tested). Totals with unknown values say so.
- [x] A recent entry can be logged again without typing its numbers.
- [x] Gallery cards show calories and protein where the recipe has them.
- [x] Nobody can read or change another person's log or targets (tested at the API and the MCP).
- [x] Backend and frontend tests pass; `CLAUDE.md` and the roadmap match.

## Decisions

- 2026-12-19 (roadmap) — Where do the values come from? → Claude's estimate, correctable; no database.
- 2026-12-19 (roadmap) — Household or personal? → The log is personal.
- 2026-12-22 — Without meal plans, what is in? → Recipes, log and targets; planned meals come later.
- 2026-12-22 — Ingredients changed in the app? → Keep the values and mark them outdated.
- 2026-12-22 — Targets? → One set, the same every day; each value optional.
- 2026-12-22 — Claude's access to log and targets? → Everything, deleting entries included.
- 2026-12-22 — The log page? → One day, and an overview of the last 7 days with their average.
- 2026-12-22 — Entries with only some values? → Yes, at least one; totals say when they are incomplete.
- 2026-12-22 — Logging the same thing again? → Picked from recent entries; no saved foods list.
- 2026-12-22 — Nutrition in the gallery? → Calories and protein on the cards.
- 2026-12-22 — Requirements and the single task T1 → approved.
- 2026-12-22 — Apps connected before this epic get the log and targets without being asked again? → Yes,
  keep the one permission for everything (answered in the epic's main session).
- 2026-12-22 — Rebased onto Households: the migration moved from 0010 to 0011. Members of a household see
  each other's nutrition and can log each other's recipes; only the owner sets a recipe's nutrition, and
  the log and targets stay private in a household too.

## Open questions

## Deferred

- How a planned meal splits its servings between people's logs → the meal-plan epic.

## Tasks

<!-- Filled in Phase 2. One block per task; as few as possible, often just one. -->

### T1 — Nutrition on recipes, the log and the targets

- **Status:** done
- **Depends on:** —
- **Goal:** the whole epic: recipes carry nutrition, each person has a private log and targets, both in
  the app and through the MCP; `CLAUDE.md` and the roadmap describe the new state.
- **Done when:** every acceptance criterion above is met. Tests cover the outdated mark for every way to
  save, a save without nutrition, setting only the nutrition, shared recipes, public links and copies,
  entries after their recipe was changed, deleted or no longer shared, incomplete totals, the 7-day
  average with empty days, another person's log and targets at the API and the MCP, the MCP tools, and
  the pages' states. In the running environment, with made-up recipes and a temporary test user (removed
  again), every scenario is walked through at desktop and phone width, and those with Claude through a
  real MCP client. The real recipes in the environment are unchanged.
- **Notes:**
  - **Built:** migration 0011 (four values and `nutrition_outdated` on `recipes`, `log_entries`,
    `nutrition_targets`); `nutrition.py` (the four values), `log.py` (log, targets, their routes); the
    rule for outdated values in `saving.py`; the MCP tools `set_nutrition`, `get_log`, `add_log_entry`,
    `update_log_entry`, `delete_log_entry`, `set_targets`, and `needs_nutrition` in `search_recipes`; in
    the app the food log page (`Log.tsx`, `EntryDialog.tsx`), **Ate this**, the form's section, the
    values on pages and cards, and the targets in Settings.
  - **Outdated:** order and headings of the lines don't count as a change; every other field does. A
    change can say `nutrition_confirmed` or `remove_nutrition`; null means "not mentioned", so a stray
    null never removes anything. The form sends nutrition only when the user did something about it.
  - **Log:** changing only the servings of an entry scales the entry's own numbers. In a total or average
    an unknown value counts as nothing and is shown as "at least". Limits: 20 servings an entry; the MCP
    reads at most 14 days at once.
  - **Checked in the app** at desktop and phone width with two temporary users and made-up recipes,
    removed again: every page, sharing with a person and by link, the outdated mark set and confirmed.
    Claude Code, connected through OAuth to a second backend with its own `ALLOWED_EMAILS`, saved a recipe
    with nutrition, filled in one without, set targets, logged two meals, suggested a dinner for the
    protein target, corrected an entry and deleted one.
  - **Not checked:** logging from a photo shown to Claude (only from a description). This environment's
    database had no recipes before the build, so there were no real ones to compare; that the migration
    leaves existing recipes alone is tested.
  - **Apps connected before** this epic can use the log and targets without being asked again: there is
    one permission for everything.

## Review

2026-12-22, by the planning session, in the running environment with two temporary users (removed again).

- **Built:** nutrition per serving on recipes with the outdated mark, the food log with its last 7 days,
  **Ate this**, logging again from recent entries, daily targets in Settings, and six MCP tools.
- **Tests:** 347 backend and 196 frontend tests pass; Ruff, oxlint and the production build are clean.
- **Checked over HTTP:** 29 checks against the API and the MCP, all fine: saving and filling in nutrition,
  the outdated mark, the log, targets, sharing, the public link, copies, entries whose recipe was
  changed, deleted or no longer shared, and that another person gets nothing.
- **Checked in the browser:** gallery, recipe and log page at desktop width; outdated mark, form,
  **Ate this**, logging again, deleting, targets and the public link at phone width.
- **Acceptance criteria:** all met.
- **Not checked:** logging from a photo shown to Claude, and filling in the real recipes (this
  environment has none).
