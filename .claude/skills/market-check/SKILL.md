---
name: market-check
description: Check whether a recipe's ingredients are available at the local Konzum market and show their prices. Provide a matched items table with prices, flag missing items, and show total estimated cost. Use this when the user wants to know if they can buy a specific recipe's ingredients at Konzum.
argument-hint: [recipe name]
allowed-tools: Read Glob Grep Bash mcp__konzum__search_items
---

# Skill: /market-check — Check Ingredient Availability at Market

Check whether a recipe's ingredients are available at the local market and show their prices.

## Input

A recipe from the conversation, named via `$ARGUMENTS` (e.g. "cold pasta salad") or pasted in. If it is not clear which one, ask the user. If the named recipe is not in the conversation, ask the user to paste its ingredients.

## Process

1. Take the full ingredients list from the recipe.
2. Search Konzum with the `search_items` tool of the `konzum` MCP, all ingredients in one call.
   - Translate ingredient names to Croatian before searching (the shop is in Croatian).
   - Prefer products marked as bought before.
3. Output a table:

   | Ingredient | Market product | Price | Found? |
   |------------|----------------|-------|--------|

4. At the end, show:
   - **Total estimated cost** (sum of matched items)
   - **Missing items** (not found in market) — user will need to source these elsewhere

## Notes

- If the `konzum` MCP is not connected, say so and point the user to `store-mcps/konzum/README.md`.
- If multiple market products match one ingredient, pick the most likely one (closest match, reasonable size/quantity).
- Note the package size or unit price when quoting prices.
