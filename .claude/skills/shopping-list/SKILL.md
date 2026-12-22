---
name: shopping-list
description: Generate a consolidated, categorized shopping list from one or more recipes, a week plan or the days planned in CEPI. Deduplicates quantities, leaves out what the household's pantry has in stock, groups items by category, and cross-references with Konzum market prices. Use this after planning a meal or a week to get a ready-to-use shopping list.
argument-hint: [saved recipes, dishes from the conversation, "week" or planned days]
allowed-tools: Read Glob Grep Bash mcp__konzum__search_items mcp__cepi__search_recipes mcp__cepi__get_recipe mcp__cepi__get_preferences mcp__cepi__get_pantry mcp__cepi__get_meal_plan
---

# Skill: /shopping-list — Generate a Shopping List

Generate a consolidated shopping list from one or more recipes, or from a week plan. Cross-reference with the local market to show prices.

## Input

The user provides either:
- One or more recipes, named via `$ARGUMENTS` or pasted in: from the conversation, or saved in CEPI
- A week plan (from the `/week` skill, or described in the conversation)
- Days in the household's meal plan in CEPI ("what we planned for this week"): read them with `get_meal_plan`

If no input is given, look at what is planned from today on, and ask the user whether the list is for those
days or something else. If a named recipe is not in the conversation, find
it with the `cepi` MCP (`search_recipes`, then `get_recipe`). If it isn't there either, ask the user to
paste its ingredients.

## Process

1. Collect all ingredients from the specified recipes. A saved recipe's amounts are for its `servings`; scale them when the user cooks for a different number. For planned days:
   - Read each planned recipe with `get_recipe`, and scale it to the meal's `servings`, which is what is cooked for everyone together.
   - Skip leftovers: they are cooked with an earlier meal. If that meal is not in these days, say so.
   - A meal that is only a text, or whose recipe can't be read, has no ingredients to take. Name these meals, and ask what to buy for them.

   Read the food preferences (`get_preferences`) for anything that decides which product to buy.
2. **Deduplicate and combine** — merge the same ingredient across recipes (e.g. "200g spinach" + "100g spinach" = "300g spinach").
3. **Compare with the pantry** (`get_pantry`), matching by name:
   - Leave out what is in stock. The pantry has no amounts, so name everything you left out, and put back what the user says is not enough. Fresh food that was last updated long ago may be gone: ask about it.
   - What is low or out stays on the list. Offer the other low or out items too, and add them if the user wants.
4. **Group by category**:
   - Produce (vegetables, fruit, herbs)
   - Meat & fish
   - Dairy & eggs
   - Pasta, rice & grains
   - Tinned & jarred goods
   - Condiments & spices
   - Other

5. Search Konzum with the `konzum` MCP's `search_items` tool, all items in one call:
   - Translate ingredient names to Croatian before searching.
   - Prefer products marked as bought before.
   - Show the matched product name and price.
   - Flag items not found in the market with ❌.

6. Output the list in a clean, copy-friendly format with a **total estimated cost** at the bottom.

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
LEFT OUT, AT HOME: [item3, item4]
```

## Notes

- If the `cepi` MCP is not connected, say once that CEPI's Settings page (click your name in the app) has the command that connects it, and that `/mcp` then signs in. Carry on without it: ask the user to paste the ingredients of saved recipes, which of the items are at home, and what is planned.
- When the user says what is at home or what they bought, update the pantry (`update_pantry`) and say what you changed. Otherwise offer it and wait for a yes; an item on the list is not bought yet.
- Round up quantities to the nearest available package size.
- Items flagged as not found should still appear in the list so the user doesn't forget them.
- Offer to put the list in the Konzum cart with `update_cart`. Never place the order; the user checks out themselves.
