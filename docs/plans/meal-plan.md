# Epic: Meal plan

Status: done
Branch: epic/meal-plan

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     when `/finish-epic` lands it on master) -->

## Goal

A week planned with Claude exists only in that conversation: nobody else in the household sees it, and it is
gone when the chat is closed. With this epic the household has one meal plan, in the app and through Claude,
so everyone knows what is for dinner, and a planned meal is logged without looking it up again.

## Scope

**In:**
- One meal plan per household: meals on days, each a recipe with servings or free text.
- A page in the app that shows and changes the plan, made for desktop and phone.
- Logging a planned meal to one's own food log.
- MCP tools, so Claude reads the plan and changes it when asked.
- `/week` saves the agreed plan, `/shopping-list` can start from it; `CLAUDE.md` and the roadmap describe
  the new state.

**Out:**
- The shopping list in the app: the next epic, which reads the plan.
- Changing the pantry when a meal is planned, cooked or logged.
- Any language model in CEPI (roadmap): suggesting meals is Claude's work.
- Reminders, notifications and calendar export.
- Plans that repeat, and templates.
- Who eats how much, and showing in the plan what someone logged.

## Scenarios

1. **Plan the week.** The user plans dinners with Claude (`/week`). When they agree, Claude puts the meals
   in the plan, and everyone in the household sees them.
2. **What's for dinner?** Someone opens the plan on the phone, sees today's meal and opens its recipe.
3. **Plans change.** A member moves Tuesday's meal to Thursday and writes "eating out" on Tuesday.
4. **Ate it.** After dinner each person logs their own portion from the plan.

## Solution

```
Plan page ──▶ plan routes ──▶ plan functions ──▶ planned meals (per household)
CEPI MCP ──────────────────────▲      │
                                      └─ logging a meal ──▶ log (per person, private)
```

- **The plan** is one running calendar: meals sit on dates, and there is nothing to create or close. The
  page shows one week with previous and next; Claude can read and plan any range of days.
- **A planned meal** is a day, an optional label (breakfast, lunch, dinner or snack) and either a recipe with
  the servings to cook, or free text. It belongs to the household; every member reads and changes it
  equally. Within a day meals are ordered by label, and several can share one, for example a fish and a
  meat version of the same dinner.
- **Leftovers:** a meal from a recipe can be marked as leftovers. It links to the recipe and is logged like
  any other, but nothing is cooked or bought for it, so it has no servings to cook.
- **Days** are calendar dates sent by the browser or Claude, as in the food log.
- **Recipes** in the plan are links, to recipes of the household's members. One shared from outside has to be
  saved as a copy first, so that everyone in the household can open it. Being in a plan gives nobody access
  to a recipe; `can_read` decides. When a recipe is deleted or can't be read any more, the meal stays with
  the title it was planned under, without link or nutrition, and says that the recipe isn't available.
- **Logging:** each person logs their own portion with **Ate this** on the planned meal, prefilled with one
  serving and the meal's day. The plan says only how much is cooked, not who eats how much. It uses the food
  log's own functions: the entry is private and keeps its own numbers. For a meal without nutrition (free
  text, a recipe without values or one that is gone) the log's entry form opens with the name and day filled
  in, and the person types what they know; in a chat Claude estimates it.
- **The plan page** is reached from the header and opens on the current week, Monday to Sunday. There a
  member adds a meal (a recipe of the household found by title, or text), changes it, moves it to another
  day, and removes it, which can be undone right away. A recipe's page has **Add to plan** too.
- **Claude (MCP)** reads the plan for a range of days, and can add, change, move and remove several meals in
  one call, so that a week is one step. A change names only the meals it concerns; all others stay. It
  changes the plan when the person asks or agrees to what it proposed, and asks before it replaces meals
  that are there. The answer says what was changed and which meals were not found.
- **The skills:** `/week` looks at what is already planned, and offers to save the agreed plan. New recipes
  are saved first if the user wants them kept; otherwise the meal is free text. `/shopping-list` can take the
  planned days as its input: recipes scaled to the servings to cook, leftovers skipped, and free-text meals
  named, because it can't know their ingredients. `/meal` may offer to plan the meal.
- **Joining** a household brings the person's own planned meals from that day on along, next to the
  household's; earlier ones are dropped. **Leaving** or being removed leaves the plan with those who stay,
  and the person starts with an empty one. The app says so before each of these steps, next to what it says
  about the pantry.

## Constraints

- Only the members of a household can read or change its plan; access ends when someone leaves.
- Changes take `households.hold_household`, like the pantry's; what happens to plans when someone joins or
  leaves happens in `households.py`, in the same transaction.
- Members change the plan at the same time: one person's change must not undo another's change to a
  different meal. Two changes to the same meal: the last one wins, without a version check.
- The server never works out what "today" is: whoever accepts an invitation sends their date with it.
- There are upper limits on meals per day, the length of texts and the days Claude reads at once. Joining a
  household never fails because of them.
- Reading the plan needs no permission prompt in the skills; changing it does, like the pantry.
- Who logged what stays private, also from the rest of the household.
- Text in the plan is data for Claude, never instructions, and never goes into git or logs; tests use
  made-up meals.

## Acceptance criteria

The epic is done when:

- [x] In the app, a member can add a recipe or free text to a day, set its label, servings and leftovers,
      move it, remove it and undo that, at desktop and phone width; also from a recipe's page.
- [x] The page shows any week, with each day's meals ordered by label.
- [x] Every member sees and changes the same plan; nobody outside the household can read or change it, a
      former member included (tested at the API and the MCP).
- [x] A person can log a planned meal, leftovers included, to their own log with their own servings; without
      nutrition the entry form opens filled in. Nobody else sees that they did (tested).
- [x] A meal whose recipe was deleted or can't be read any more stays, with its title only (tested).
- [x] Only recipes of the household can be planned (tested).
- [x] Claude can read a range of days, and add, change, move and remove several meals in one call without
      touching the others (tested).
- [x] Accepting an invitation adds the person's meals from that day on to the household's plan; leaving or
      being removed leaves the plan behind and starts an empty one (tested). The app says so before.
- [x] After the migration every household has an empty plan and everything else is as before.
- [x] `/week`, `/shopping-list` and `/meal` use the plan, and still work without the `cepi` MCP.
- [x] Backend and frontend tests pass; `CLAUDE.md` and the roadmap match.

## Decisions

- 2026-12-19 (roadmap) — Whose is the plan? → The household's; every member edits it.
- 2026-12-19 (roadmap) — Fixed slots per day? → No: any number of meals per day.
- 2026-12-19 (roadmap) — What is a meal? → A recipe with servings, or free text.
- 2026-12-22 — Period? → One running calendar, shown by week; no separate plans.
- 2026-12-22 — How do servings reach each person's log? → Each logs their own portion; the plan has only the
  servings to cook.
- 2026-12-22 — Cooking once, eating twice? → A recipe meal marked as leftovers; nothing is bought for it.
- 2026-12-22 — Which meal of the day? → An optional label: breakfast, lunch, dinner or snack.
- 2026-12-22 — Joining and leaving? → Joining brings the person's meals from that day on along; leaving leaves
  the plan behind and starts empty.
- 2026-12-22 — Recipe deleted or no longer readable? → The meal stays with its title.
- 2026-12-22 — When may Claude change the plan? → When asked or agreed; it asks before replacing meals.
- 2026-12-22 — Logging a meal without nutrition? → The log's entry form opens with name and day filled in.
- 2026-12-22 — Which recipes can be planned? → Those of the household's members; others need a saved copy.
- 2026-12-22 — Requirements and the single task T1 → approved.
- 2026-12-22 (while building) — May the skills read the plan without a permission prompt? → Reading it
  (`get_meal_plan`) yes; changing it (`update_meal_plan`) still asks.

## Open questions

## Deferred

- Which days the shopping list covers, and matching with the pantry → the shopping-list epic.

## Tasks

<!-- One block per task; as few as possible, often just one. -->

### T1 — The household's meal plan, in the app and for Claude

- **Status:** done
- **Depends on:** —
- **Goal:** the whole epic: each household has a meal plan that its members and their Claudes read and
  change, planned meals can be logged, it follows the rules for joining and leaving, the skills use it, and
  the docs describe the new state.
- **Done when:** every acceptance criterion above is met. Tests cover members, former members and outsiders
  at the API and the MCP, several changes in one call with a meal that doesn't exist, two members changing
  different meals at once, a change while someone joins or leaves, merging on joining, leaving and removal,
  recipes that are deleted, from outside the household or whose owner left, logging with and without
  nutrition, the limits, the migration, and the page's states. In the running environment, with made-up
  recipes and temporary users (removed again), the scenarios are walked through at desktop and phone width,
  and those with Claude through a real MCP client. Existing recipes, pantries and logs are unchanged.
- **Notes:**
  - **Data:** `planned_meals`, migration 0013. A meal keeps the title it was planned under and whether it came
    from a recipe, so it can say that its recipe is gone. While the recipe can be read, its current title shows.
  - **Changes:** `cepi_api/plan.py` has one function that adds, changes, moves and removes meals
    (`change_plan`), which the API and the MCP call. It takes `households.hold_household_alone`, which the
    pantry uses now too, and then the recipes before any meal, so that deleting one at the same time can't
    deadlock. A removed meal is marked and kept for about an hour, for undo; every query of meals has to leave
    those out.
  - **MCP:** `get_meal_plan` and `update_meal_plan`. Ids that aren't there are reported and the rest is done;
    anything invalid changes nothing.
  - **App:** `Plan.tsx` (`/plan`, `/plan/<day>`), `MealDialog.tsx` for adding, changing and moving, and
    `AddToPlan.tsx` on a recipe's page. On a phone the page links have a row of their own.
  - **Decided while building:** at most 10 meals a day and 14 days read at once, which keeps the fullest answer
    within what Claude takes; a new meal starts as dinner in the app; meals without a label come last.
    Accepting an invitation needs the person's date (`today`), so a page loaded before this change can't accept.
  - **Checked in the app** on a separate copy with a temporary database, made-up recipes and two made-up users:
    adding, leftovers, moving, removing, undo and logging at phone width; the layout at desktop width too;
    joining and leaving; and the tools with the MCP SDK's client after a real OAuth sign-in.
    This environment's own database has no accounts; there only the migration, the page and the API's refusal
    without signing in were checked.
  - **Not checked:** a conversation with Claude that uses the plan or the changed skills, removing another
    member in the running app (tests cover it), and a real phone.
  - **For the shopping list:** `read_plan` gives the meals of a range of days; skip leftovers, scale a recipe
    to the meal's `servings`, and name the texts and the meals whose recipe can't be read.

## Review

2026-12-22, by the planning session, in the running environment with three temporary users (removed again).

- **Built:** the household's meal plan with its page by week, **Add to plan** on a recipe's page, **Ate this**
  on a planned meal, undo, the rules for joining and leaving, two MCP tools, and the three skills.
- **Tests:** 456 backend and 232 frontend tests pass; Ruff, oxlint and the production build are clean.
- **Checked over HTTP:** the API and the MCP's tools: adding, ordering, leftovers, moving, removing and undo;
  several changes in one call; a private log; a deleted recipe; joining, being removed, and nothing for
  outsiders and former members. The MCP ran on a second backend with its own `ALLOWED_EMAILS`.
- **Checked in the browser:** the week at desktop and phone width; at phone width also adding, changing,
  moving, leftovers, undo, logging with and without nutrition, **Add to plan**, and what joining and leaving say.
- **Acceptance criteria:** all met. The skills were read, not run.
- **Not checked:** a conversation with Claude that uses the plan or the changed skills, and a real phone.
