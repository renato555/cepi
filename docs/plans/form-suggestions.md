# Epic: Form suggestions

Status: done
Branch: epic/form-suggestions

<!-- Status: draft → tasks → ready → building → review → done (set when the user approves,
     when `/finish-epic` lands it on master) -->

## Goal

Many fields start empty although CEPI knows what is likely to go in. With this epic such a field suggests it as
soon as someone is in it, with the dish's photo where there is one, so that most things are chosen, not typed.

## Survey

46 fields in the web app's forms and dialogs. Nine could suggest something; one of them, a meal's "What", belongs
to the epic `recipe-filters`.

| # | Field | Today | Could suggest |
|---|---|---|---|
| 1 | Food log, "What" | what the person logged before, as text | the day's planned meals, what they logged before, and the household's recipes, with photos |
| 2 | Groceries, "Add an item" (to buy, at home) | names, only after typing, by alphabet | at once: what the coming days need, then what the household's recipes use most |
| 3 | Groceries, "Unit" | always "piece" | the unit the item usually has |
| 4 | Edit recipe, "Item" | names, only after typing, by alphabet | at once: what the person's recipes use most |
| 5 | Edit recipe, "Unit" | empty | the unit the item usually has |
| 6 | Edit recipe, "Extra text" | nothing | what was written for this item before ("diced") |
| 7 | Edit recipe, "Group heading" | an example | headings from the person's other recipes |
| 8 | "A wish for the photo" | an example | a few ready wishes, the same for everyone |
| 9 | Add a meal, "What" | recipes, only after typing | recipes with photos: built by `recipe-filters` |

What stays as it is:

| Fields | Why |
|---|---|
| Amounts, servings, times, nutrition (11) | numbers; those with a likely value start with it |
| Days (3) | start with the right day, and have a calendar |
| Ticks (10) | nothing to suggest |
| "Find a recipe", "Find an item" | already narrow the list under them |
| A meal's label, an item's shop section | short fixed lists that start with the likely choice |
| An item's note | about this one pack; an old one would mislead |
| Title, description, steps, notes, photo of a recipe | the recipe's own; Claude writes them |
| Preferences, daily targets | personal; Claude works them out with the person |
| Email address of an invitation | CEPI must not say which addresses it knows |

## Scope

**In:** the food log's "What" (1), and the item and unit when adding to the groceries (2, 3).

**Out:** the other fields of the survey (4–8), the meal dialog (9, epic `recipe-filters`), pictures of ingredients.

## Solution

- **One component.** `Combobox` stays the field for anything that is suggested, and what is typed stays possible. It
  can now suggest at once (`atOnce`), show a photo and a line under the name, and pass on what else a suggestion says
  (`onChoose`). Without a photo there is the empty plate. A long list scrolls. The edit form's "Item" uses it as before.
- **Food log.** First what is planned for the entry's day, then the last six things the person logged, then the
  household's recipes; typing searches all of them. Choosing a recipe links it and fills in one serving; choosing
  something logged before fills in its numbers and servings, as until now. All of it comes from existing routes, so
  what may be read is decided by `can_read`, and the log is only ever the person's own.
- **Groceries.** To buy: first what the next seven days need, with the days, then what most recipes use. Until something
  is typed, what is on the list or at home is left out. At home: what most recipes use and isn't there. The unit is
  the one the item has on the list, else the one recipes mostly use, else "piece", until someone chooses one.
- **API.** `GET /api/groceries/suggestions` gives each name with its usual unit, what most recipes use first. No new
  route, no change to the database.

## Acceptance criteria

- [x] In these fields suggestions show as soon as the field has the focus; typing narrows them; free text still works.
- [x] The food log suggests planned meals, earlier entries and recipes, with photos or an empty plate.
- [x] Nobody is suggested what someone else logged.
- [x] The groceries suggest what the coming days need first, and the unit follows the item.
- [x] It works with the keyboard and at 360 px, in light and dark, and options have a name for screen readers.
- [x] All tests, linters and the build pass.

## Decisions

- 2026-12-22 — Which of 1–8 to build? → The food log (1) and the groceries (2, 3). Not the edit form (4–7), and not the
  wish for a photo (8).
- 2026-12-22 — Pictures of ingredients? → No, text only.

## Tasks

### T1 — Suggestions in the food log and the groceries

- **Status:** done
- **Depends on:** —
- **Goal:** the solution above.
- **Done when:** the acceptance criteria are met.
- **Notes:** The meal dialog keeps the list that `recipe-filters` built (`RecipeSuggestions.tsx`), because it stays in
  sight. The older `.suggestions` style went when this epic landed after it: nothing used it any more.

## Review

- Tests: 495 of the backend and 259 of the frontend pass, as do both linters and the build.
- Tried in the running app in Chrome with made-up people and recipes, which are removed again: both forms, with keyboard
  and mouse, at 1100 and 360 px; the food log in light at 1100 px and in dark at 360 px, the groceries in both.
- Not tried: a real phone, and a screen reader itself; only the roles and names it reads were checked.
- The list covers the fields under it while it is open. Escape, Tab or choosing closes it.
- Landed after `recipe-filters`: on both together 502 backend and 276 frontend tests pass, and both were tried side by
  side in the running app at 1280 and 360 px.
