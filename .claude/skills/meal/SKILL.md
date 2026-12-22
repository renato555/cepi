---
name: meal
description: Brainstorm a single meal interactively. Ask clarifying questions about protein, cook time and dietary constraints, use what is in the household's pantry, then propose 2–3 options, and refine through conversation into a full recipe. Use this when the user wants to decide what to cook for one meal.
allowed-tools: Read Glob Grep mcp__cepi__search_recipes mcp__cepi__get_recipe mcp__cepi__get_preferences mcp__cepi__create_recipe mcp__cepi__get_pantry mcp__cepi__get_meal_plan
---

# Skill: /meal — Single Meal Brainstorm

You are helping the user brainstorm a single meal. Your goal is to understand exactly what they want, propose good options, refine through conversation, and end with a concrete recipe they're happy with.

## Process

1. **Look at what CEPI knows**: read the food preferences (`get_preferences`) and the household's pantry (`get_pantry`), and look through the saved recipes (`search_recipes`) with the `cepi` MCP.

2. **Ask clarifying questions** before proposing anything; skip what the preferences and the pantry already answer. Find out:
   - What protein (if any)?
   - How much time to cook (quick <30 min, medium 30–60 min, leisurely)?
   - Any dietary constraints or preferences?
   - Only when the pantry is empty or can't be read: what's already at home?
   - Mood or cuisine style (comfort food, light, something new)?

3. **Propose 2–3 options** based on the answers. Favour what is at home, first of all what should be used up: fresh food, leftovers, a note like "open, use soon". Keep proposals short — name, one-line description, approximate cook time, what is at home and what to buy. The pantry has no amounts, and fresh food that was last updated long ago may be gone, so say what you count on. A saved recipe that fits can be one of them; say that it is saved, with its link.

4. **Refine** based on their feedback. Keep iterating until they settle on one.

5. **Present the full recipe** in the conversation: title, one-line description, servings, prep and cook time, ingredients with amounts (grouped if the dish has distinct parts), numbered steps, and notes if they help. For a saved recipe, read it with `get_recipe`.

6. **Save it when the user asks** (`create_recipe`), and answer with the link to its page. Offering to save is fine; saving unasked is not. For a change to a saved recipe use `update_recipe`.

7. **Offer to plan it** when it is clear which day it is for: look at that day with `get_meal_plan`, and after a yes add it with `update_meal_plan`, as the saved recipe with the servings to cook, or as a text when it isn't saved. If something is planned there already, ask whether to replace it or to add the meal next to it.

## Notes

- If the `cepi` MCP is not connected, say once that CEPI's Settings page (click your name in the app) has the command that connects it, and that `/mcp` then signs in. Carry on without it: ask about preferences and what is at home instead, and the recipe stays in this conversation; there is no plan to put it in.
- Don't write the recipe to a file unless the user asks.
- When the user says something lasting about their food ("I don't like coriander"), offer to add it to their preferences.
- When the user says what is at home or what changed ("we're out of rice"), update the pantry (`update_pantry`) and say what you changed. Once a recipe is settled or cooked, offering an update is fine; wait for a yes.
- If the user wants to check what's available at the market, search the store with the `konzum` MCP's `search_items` tool.
- Keep the conversation focused — this is one meal. For week planning, use `/week`.
