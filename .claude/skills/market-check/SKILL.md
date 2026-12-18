---
name: market-check
description: Check whether a recipe's ingredients are available at the local Konzum market and show their prices. Provide a matched items table with prices, flag missing items, and show total estimated cost. Use this when the user wants to know if they can buy a specific recipe's ingredients at Konzum.
argument-hint: [recipe-name or path]
allowed-tools: Read Glob Grep Bash mcp__konzum__search_items
---

# Skill: /market-check — Check Ingredient Availability at Market

Check whether a recipe's ingredients are available at the local market and show their prices.

## Input

The user provides a recipe — either by name (e.g. "cold pasta salad") or file path (e.g. `recipes/cold-pasta-salad/recipe.json`). If not provided via `$ARGUMENTS`, ask the user which recipe to check.

## Process

1. Read the recipe from `recipes/<name>/recipe.json`.
2. Extract the full ingredients list.
3. Search Konzum with the `search_items` tool of the `konzum` MCP, all ingredients in one call.
   - Translate ingredient names to Croatian before searching (the shop is in Croatian).
   - Prefer products marked as bought before.
4. Output a table:

   | Ingredient | Market product | Price | Found? |
   |------------|----------------|-------|--------|

5. At the end, show:
   - **Total estimated cost** (sum of matched items)
   - **Missing items** (not found in market) — user will need to source these elsewhere

## Notes

- If the `konzum` MCP is not connected, say so and point the user to `store-mcps/konzum/README.md`.
- If multiple market products match one ingredient, pick the most likely one (closest match, reasonable size/quantity).
- Note the package size or unit price when quoting prices.
