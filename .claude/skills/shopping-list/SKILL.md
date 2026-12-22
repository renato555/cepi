---
name: shopping-list
description: Generate a consolidated, categorized shopping list from one or more recipes, a week plan or the days planned in CEPI. Deduplicates quantities, leaves out what the household's pantry has in stock, groups items by category, cross-references with Konzum market prices, and can go on the household's shopping list in CEPI. Use this after planning a meal or a week to get a ready-to-use shopping list.
argument-hint: [saved recipes, dishes from the conversation, "week" or planned days]
allowed-tools: Read Glob Grep Bash mcp__konzum__search_items mcp__cepi__search_recipes mcp__cepi__get_recipe mcp__cepi__get_preferences mcp__cepi__get_pantry mcp__cepi__get_meal_plan mcp__cepi__get_shopping_list mcp__cepi__get_planned_needs
---

# Skill: /shopping-list — Generate a Shopping List

Generate a consolidated shopping list from one or more recipes, or from a week plan. Cross-reference with the local market to show prices.

The household has one shopping list in CEPI, which everyone in it sees and ticks off in the store. With the `cepi` MCP connected, the result goes there when the user agrees.

## Input

The user provides either:
- One or more recipes, named via `$ARGUMENTS` or pasted in: from the conversation, or saved in CEPI
- A week plan (from the `/week` skill, or described in the conversation)
- Days in the household's meal plan in CEPI ("what we planned for this week"): `get_planned_needs` says what they need
- What is on the household's list in CEPI already ("what do we need?", "put our list in the cart"): read it with `get_shopping_list`, and go straight to step 5

If no input is given, read the household's list and what is planned from today on, and ask the user whether they
want the list as it is, those days on it, or something else. If a named recipe is not in the conversation, find
it with the `cepi` MCP (`search_recipes`, then `get_recipe`). If it isn't there either, ask the user to
paste its ingredients.

## Process

1. Collect all ingredients from the specified recipes. A saved recipe's amounts are for its `servings`; scale them when the user cooks for a different number. For planned days `get_planned_needs` does steps 1 and 2 and compares with the pantry: it scales, adds up, leaves out the meals the list covers already, and says what is in stock or optional. Don't work that out again. It names the meals whose ingredients CEPI doesn't know: ask what to buy for them.

   Read the food preferences (`get_preferences`) for anything that decides which product to buy.
2. **Deduplicate and combine** — merge the same ingredient across recipes (e.g. "200g spinach" + "100g spinach" = "300g spinach").
3. **Compare with the pantry** (`get_pantry`), matching by name:
   - Leave out what is in stock. The pantry has no amounts, so name everything you left out, and put back what the user says is not enough. Fresh food that was last updated long ago may be gone: ask about it.
   - What is low or out is on the household's list already, unless someone took it off. Show it with the rest.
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

7. **Offer to put it on the household's list** in CEPI, and wait for a yes. Show what is on it already (`get_shopping_list`), so that nothing is added twice. Then:
   - Planned days: `add_planned_days`, with the in-stock or optional items the user wants in `take`. Don't add their ingredients one by one: the list would not know which meals it covers.
   - Everything else: one `update_shopping_list` call, with the items under the names the recipes use (in English, without product names or prices).
   - Say what changed. The products and prices stay in this conversation.

8. **Offer the store**: put the products in the Konzum cart with `update_cart`, after a yes. Never place the order; the user checks out themselves.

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

- If the `cepi` MCP is not connected, say once that CEPI's Settings page (click your name in the app) has the command that connects it, and that `/mcp` then signs in. Carry on without it: ask the user to paste the ingredients of saved recipes, which of the items are at home, and what is planned. The list then stays in this conversation.
- When the user says what they bought, or that they are done shopping, use `finish_shopping`: it takes those items off the list and puts them in the pantry. A filled cart is not bought yet.
- When the user says what is at home, update the pantry (`update_pantry`) and say what you changed. Otherwise offer it and wait for a yes.
- When `get_shopping_list` says that the meal plan changed, tell the user, and offer to bring the list up to date (`follow_meal_plan`).
- Round up quantities to the nearest available package size.
- Items flagged as not found should still appear in the list so the user doesn't forget them.
