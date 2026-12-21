# Roadmap

The epics CEPI is heading for, in build order. Each becomes its own plan (`<slug>.md`) through
`/plan-epic`; this file only holds the order, what each covers and the decisions that cut across
them. Brainstormed 2026-12-19.

| # | Epic | Covers | Needs |
|---|---|---|---|
| 1 | recipe-gallery | Google sign-in, recipes in the database, gallery and detail page (on `master`) | — |
| 2 | structured-ingredients | Amount, unit and item per ingredient line; servings as a number; scaling (done) | 1 |
| 3 | recipe-editor | Edit and delete recipes in a form, structured ingredient fields included; photo upload; the recipe API, creating included, that the MCP reuses (done) | 2 |
| 4 | cepi-mcp | Next. Remote MCP behind Google sign-in: search, get, create (the only way to add one), update recipes; preferences text | 3 |
| 5 | recipe-photos | "Generate photo" for recipes without one, in the app and as an MCP tool (Gemini, quota) | 3 |
| 6 | households | Invite by email; recipes, pantry, plans and shopping list belong to the household | 1 |
| 7 | pantry | Items the household keeps at home: in stock, low, out; "restock" adds to the shopping list | 6 |
| 8 | meal-plan | Meals per day over a period: a recipe with servings, or free text ("leftovers") | 2, 6 |
| 9 | shopping-list | From the meal plan and pantry restock, minus what is at home; ticked off in the store; Claude hands it to a store MCP | 7, 8 |
| 10 | nutrition | Calories, protein, carbs, fat per serving; a daily log per person; targets | 2, 8 |

Photos (5) can go anywhere after 3. Households (6) come before pantry and meal plans, so those are
household-owned from the start.

## Decisions

- **The recipe form comes before the MCP** (confirmed 2026-12-21), but only edits and deletes: typing
  a recipe in is too much work, so adding recipes returns with the MCP (epic 4).
- **Households own shared data.** Recipes, pantry, meal plans and the shopping list belong to a
  household and everyone in it edits them. A person's preferences text and nutrition log stay
  personal. Every user has a household, even alone; recipes move from the user to it in epic 6.
- **The MCP is the AI.** CEPI calls no language model: Claude in the user's own chat writes recipes,
  reads food photos and estimates nutrition, then stores the result through MCP tools. Generated
  recipe photos (Gemini) are the one paid AI feature.
- **Nutrition per recipe is Claude's estimate**, filled in when a recipe is saved and correctable in
  the app. No nutrition database.
- **The daily log** gets entries three ways: from a planned meal ("ate this"), typed in by hand, or
  sent by Claude (for example estimated from a photo).
- **Meal-plan days hold free-form meals**: any number of named meals per day, no fixed slots.
- **Preferences** are one markdown text per person, edited in the app; the MCP tells Claude to read
  it (and the household members' texts) before suggesting meals.

## Open

- How a meal-plan entry splits servings between people for each one's nutrition log.
- Meal-plan period: always a week, or any range of days?
