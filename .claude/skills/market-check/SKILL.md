---
name: market-check
description: Check whether a recipe's ingredients are available at the local Konzum market and show their prices. Provide a matched items table with prices, flag missing items, and show total estimated cost. Use this when the user wants to know if they can buy a specific recipe's ingredients at Konzum.
argument-hint: [recipe name]
allowed-tools: Read Glob Grep Bash mcp__konzum__search_items mcp__cepi__search_recipes mcp__cepi__get_recipe mcp__cepi__get_preferences
---

# Skill: /market-check — Check Ingredient Availability at Market

Check whether a recipe's ingredients are available at the local market and show their prices.

## Input

A recipe named via `$ARGUMENTS` (e.g. "cold pasta salad") or pasted in: from the conversation, or saved in CEPI. If it is not clear which one, ask the user. If the named recipe is not in the conversation, find it with the `cepi` MCP (`search_recipes`, then `get_recipe`). If it isn't there either, ask the user to paste its ingredients.

## Process

1. Take the full ingredients list from the recipe. Read the food preferences (`get_preferences`) for anything that decides which product to pick.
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

- If the `cepi` MCP is not connected, say once that CEPI's Settings page (click your name in the app) has the command that connects it, and that `/mcp` then signs in. Carry on without it: ask the user to paste the ingredients of a saved recipe.
- If the `konzum` MCP is not connected, say so and point the user to `store-mcps/konzum/README.md`.
- If multiple market products match one ingredient, pick the most likely one (closest match, reasonable size/quantity).
- Note the package size or unit price when quoting prices.
