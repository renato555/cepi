---
name: shopping-list
description: Generate a consolidated, categorized shopping list from one or more recipes or a week plan. Deduplicates quantities, groups items by category, and cross-references with Konzum market prices. Use this after planning a meal or a week to get a ready-to-use shopping list.
argument-hint: [dishes from the conversation or "week"]
allowed-tools: Read Glob Grep Bash mcp__konzum__search_items
---

# Skill: /shopping-list — Generate a Shopping List

Generate a consolidated shopping list from one or more recipes, or from a week plan. Cross-reference with the local market to show prices.

## Input

The user provides either:
- One or more recipes from the conversation, named via `$ARGUMENTS` or pasted in
- A week plan (from the `/week` skill, or described in the conversation)

If no input is given, ask the user what the list is for. If a named recipe is not in the conversation, ask
the user to paste its ingredients.

## Process

1. Collect all ingredients from the specified recipes.
2. **Deduplicate and combine** — merge the same ingredient across recipes (e.g. "200g spinach" + "100g spinach" = "300g spinach").
3. **Group by category**:
   - Produce (vegetables, fruit, herbs)
   - Meat & fish
   - Dairy & eggs
   - Pasta, rice & grains
   - Tinned & jarred goods
   - Condiments & spices
   - Other

4. Search Konzum with the `konzum` MCP's `search_items` tool, all items in one call:
   - Translate ingredient names to Croatian before searching.
   - Prefer products marked as bought before.
   - Show the matched product name and price.
   - Flag items not found in the market with ❌.

5. Output the list in a clean, copy-friendly format with a **total estimated cost** at the bottom.

## Output format

```
SHOPPING LIST
=============

PRODUCE
- Spinach (300g) → Svježi špinat 200g K Plus — €1.85 x2
- Cherry tomatoes (200g) → Rajčica cherry 250g — €2.10

MEAT
- Chicken breast (500g) → Pileći file 500g — €5.90

...

TOTAL ESTIMATED: ~€XX
NOT FOUND IN MARKET: [item1, item2]
```

## Notes

- Round up quantities to the nearest available package size.
- Items flagged as not found should still appear in the list so the user doesn't forget them.
- Offer to put the list in the Konzum cart with `update_cart`. Never place the order; the user checks out themselves.
