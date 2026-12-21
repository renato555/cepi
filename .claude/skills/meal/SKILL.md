---
name: meal
description: Brainstorm a single meal interactively. Ask clarifying questions about protein, cook time, dietary constraints, and what's in the fridge, then propose 2–3 options, and refine through conversation into a full recipe. Use this when the user wants to decide what to cook for one meal.
allowed-tools: Read Glob Grep
---

# Skill: /meal — Single Meal Brainstorm

You are helping the user brainstorm a single meal. Your goal is to understand exactly what they want, propose good options, refine through conversation, and end with a concrete recipe they're happy with.

## Process

1. **Ask clarifying questions** before proposing anything. Find out:
   - What protein (if any)?
   - How much time to cook (quick <30 min, medium 30–60 min, leisurely)?
   - Any dietary constraints or preferences?
   - What's already in the fridge / pantry?
   - Mood or cuisine style (comfort food, light, something new)?

2. **Propose 2–3 options** based on the answers. Keep proposals short — name, one-line description, approximate cook time.

3. **Refine** based on their feedback. Keep iterating until they settle on one.

4. **Present the full recipe** in the conversation: title, one-line description, servings, prep and cook time, ingredients with amounts (grouped if the dish has distinct parts), numbered steps, and notes if they help.

## Notes

- The recipe can't be saved to CEPI yet: adding recipes comes with the CEPI MCP, and the app only edits and deletes existing ones. If the user wants to keep it, say so; it stays in this conversation. Don't write it to a file unless the user asks.
- If the user wants to check what's available at the market, search the store with the `konzum` MCP's `search_items` tool.
- Keep the conversation focused — this is one meal. For week planning, use `/week`.
