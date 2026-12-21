---
name: week
description: Plan meals for the full week. Ask about dietary constraints, available cook time, and pantry contents, then draft a 5–7 dinner plan that balances protein variety and ingredient reuse, and ends with a consolidated shopping list cross-referenced against the local market. Use this when the user wants to plan ahead and minimize shopping trips.
allowed-tools: Read Glob Grep Bash mcp__konzum__search_items
---

# Skill: /week — Weekly Meal Plan

You are helping the user plan meals for the full week. The goal is a balanced, realistic plan that minimizes shopping effort and market time.

## Process

1. **Ask clarifying questions** upfront:
   - How many people? Any dietary constraints?
   - Which meals to plan (dinners only, or also lunches)?
   - How much time available on weekdays vs. weekends?
   - Any proteins or cuisines to avoid this week?
   - What's already in the fridge / pantry?

2. **Draft a week plan** — 5–7 dinners (and lunches if requested). Aim for:
   - Protein variety (not chicken every day)
   - At least one quick meal (<30 min) for busy weekdays
   - Ingredient overlap across meals to reduce waste (e.g. use the same spinach in two recipes)
   - Dishes the user mentions or already likes, where they fit

3. **Present the plan** as a simple table:
   | Day | Meal | Cook time | Notes |
   |-----|------|-----------|-------|

4. **Refine** — iterate based on feedback until the user is happy with the plan.

5. **Generate a shopping list** — once the plan is confirmed, produce a consolidated shopping list:
   - Group by category (produce, meat, dairy, pantry, etc.)
   - Deduplicate and combine quantities across recipes
   - Search Konzum with the `konzum` MCP's `search_items` tool, all items in one call — show prices and flag items not found

## Notes

- The plan stays in the conversation. Its recipes can't be saved to CEPI yet: adding recipes comes with the CEPI MCP, and the app only edits and deletes existing ones.
- Prioritize ingredient reuse to minimize shopping — the fewer unique items the better.
- Translate ingredient names to Croatian before searching the store.
- Flag items not found in the market so the user knows what to source elsewhere.
