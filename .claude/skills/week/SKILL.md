---
name: week
description: Plan meals for the full week. Ask about dietary constraints and available cook time, use what is in the household's pantry, then draft a 5–7 dinner plan that balances protein variety and ingredient reuse, and can be saved in the household's meal plan, and ends with a consolidated shopping list cross-referenced against the local market. Use this when the user wants to plan ahead and minimize shopping trips.
allowed-tools: Read Glob Grep Bash mcp__konzum__search_items mcp__cepi__search_recipes mcp__cepi__get_recipe mcp__cepi__get_preferences mcp__cepi__create_recipe mcp__cepi__get_pantry mcp__cepi__get_meal_plan mcp__cepi__get_shopping_list mcp__cepi__get_planned_needs
---

# Skill: /week — Weekly Meal Plan

You are helping the user plan meals for the full week. The goal is a balanced, realistic plan that minimizes shopping effort and market time.

## Process

1. **Look at what CEPI knows**: read the food preferences (`get_preferences`) and the household's pantry (`get_pantry`), and look through the saved recipes (`search_recipes`) with the `cepi` MCP. Read what the household has already planned for those days (`get_meal_plan`), and say what is there: plan around it, unless the user wants it changed.

2. **Ask clarifying questions** upfront; skip what the preferences, the pantry and the plan already answer:
   - Which days, when it is not clear?
   - How many people? Any dietary constraints?
   - Which meals to plan (dinners only, or also lunches)?
   - How much time available on weekdays vs. weekends?
   - Any proteins or cuisines to avoid this week?
   - Only when the pantry is empty or can't be read: what's already at home?

3. **Draft a week plan** — 5–7 dinners (and lunches if requested). Aim for:
   - Using up what is at home, fresh food and leftovers early in the week. Fresh food that was last updated long ago may be gone, so say what you count on
   - Protein variety (not chicken every day)
   - At least one quick meal (<30 min) for busy weekdays
   - Ingredient overlap across meals to reduce waste (e.g. use the same spinach in two recipes)
   - Cooking once and eating twice where it suits the user: more servings on the first day, leftovers on a later one
   - Saved recipes and dishes the user mentions or already likes, where they fit

4. **Present the plan** as a simple table, with a link for every saved recipe:
   | Day | Meal | Cook time | Notes |
   |-----|------|-----------|-------|

5. **Refine** — iterate based on feedback until the user is happy with the plan.

6. **Offer to save the plan**, so that everyone in the household sees it in CEPI, and wait for a yes. Then:
   - First save the new recipes that the user wants to keep (`create_recipe`, one call per recipe). A dish that isn't kept is planned as a text.
   - Put the meals in with one `update_meal_plan` call: the day, the label (dinner, lunch …), and the recipe with the servings to cook for everyone together, or as `leftovers`.
   - Ask before replacing or removing a meal that is already there. New meals are added next to it.
   - Say what was saved, with the links of new recipes.

7. **Generate a shopping list** — once the plan is confirmed, produce a consolidated shopping list. When the plan was saved, `get_planned_needs` says what those days need, scaled and added up, and what of it is in stock or optional; add what the meals planned as a text need. Otherwise take the ingredients of saved recipes from `get_recipe`, scaled to the servings to cook; nothing is bought for leftovers:
   - Group by category (produce, meat, dairy, pantry, etc.)
   - Deduplicate and combine quantities across recipes
   - Leave out what the pantry has in stock, and say what you left out: it has no amounts, so the user may still need more. What is low or out there is on the household's list already (`get_shopping_list`), unless someone took it off
   - Search Konzum with the `konzum` MCP's `search_items` tool, all items in one call — show prices and flag items not found

8. **Offer to put it on the household's shopping list** in CEPI, and wait for a yes. Use `add_planned_days` for what was saved in the plan, so that the list knows which meals it covers, and one `update_shopping_list` call for the rest. Then offer to put the products in the Konzum cart (`update_cart`). Never place the order; the user checks out themselves.

## Notes

- Offering to save the plan or a recipe is fine; saving unasked is not.
- If the `cepi` MCP is not connected, say once that CEPI's Settings page (click your name in the app) has the command that connects it, and that `/mcp` then signs in. Carry on without it: ask about preferences and what is at home instead, and the plan, the recipes and the shopping list stay in this conversation.
- When the user says what is at home or what changed ("we're out of rice"), update the pantry (`update_pantry`) and say what you changed. After planning or shopping, offering an update is fine; wait for a yes.
- Prioritize ingredient reuse to minimize shopping — the fewer unique items the better.
- Translate ingredient names to Croatian before searching the store.
- Flag items not found in the market so the user knows what to source elsewhere.
