---
name: week
description: Plan meals for the full week. Ask about dietary constraints and available cook time, use what is in the household's pantry, then draft a 5–7 dinner plan that balances protein variety and ingredient reuse, and ends with a consolidated shopping list cross-referenced against the local market. Use this when the user wants to plan ahead and minimize shopping trips.
allowed-tools: Read Glob Grep Bash mcp__konzum__search_items mcp__cepi__search_recipes mcp__cepi__get_recipe mcp__cepi__get_preferences mcp__cepi__create_recipe mcp__cepi__get_pantry
---

# Skill: /week — Weekly Meal Plan

You are helping the user plan meals for the full week. The goal is a balanced, realistic plan that minimizes shopping effort and market time.

## Process

1. **Look at what CEPI knows**: read the food preferences (`get_preferences`) and the household's pantry (`get_pantry`), and look through the saved recipes (`search_recipes`) with the `cepi` MCP.

2. **Ask clarifying questions** upfront; skip what the preferences and the pantry already answer:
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
   - Saved recipes and dishes the user mentions or already likes, where they fit

4. **Present the plan** as a simple table, with a link for every saved recipe:
   | Day | Meal | Cook time | Notes |
   |-----|------|-----------|-------|

5. **Refine** — iterate based on feedback until the user is happy with the plan.

6. **Generate a shopping list** — once the plan is confirmed, produce a consolidated shopping list. Take the ingredients of saved recipes from `get_recipe`, for the number of people planned:
   - Group by category (produce, meat, dairy, pantry, etc.)
   - Deduplicate and combine quantities across recipes
   - Leave out what the pantry has in stock, and say what you left out: it has no amounts, so the user may still need more. Offer what is low or out there and not on the list yet
   - Search Konzum with the `konzum` MCP's `search_items` tool, all items in one call — show prices and flag items not found

7. **Save new recipes when the user asks** (`create_recipe`), one call per recipe, and answer with their links. Offering to save is fine; saving unasked is not.

## Notes

- The plan itself stays in the conversation; CEPI has no meal plans yet.
- If the `cepi` MCP is not connected, say once that CEPI's Settings page (click your name in the app) has the command that connects it, and that `/mcp` then signs in. Carry on without it: ask about preferences and what is at home instead, and the recipes stay in this conversation.
- When the user says what is at home or what changed ("we're out of rice"), update the pantry (`update_pantry`) and say what you changed. After planning or shopping, offering an update is fine; wait for a yes.
- Prioritize ingredient reuse to minimize shopping — the fewer unique items the better.
- Translate ingredient names to Croatian before searching the store.
- Flag items not found in the market so the user knows what to source elsewhere.
