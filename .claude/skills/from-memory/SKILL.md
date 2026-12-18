---
name: from-memory
description: Reconstruct a recipe the user remembers from memory — rough notes, remembered steps, or a family recipe. Ask clarifying questions to fill gaps, reconstruct the full recipe, review with the user, then save it. Use this when the user wants to document something they already know how to cook.
allowed-tools: Read Write Glob
---

# Skill: /from-memory — Reconstruct a Recipe from Memory

The user describes a dish they know from memory (rough notes, remembered steps, a family recipe). Help them reconstruct it into a proper recipe and save it.

## Process

1. **Read the input** — the user may paste notes directly into the conversation.

2. **Ask clarifying questions** if anything is unclear:
   - Quantities missing? Estimate and confirm.
   - Steps vague? Ask what they remember about texture, timing, heat level.
   - Dish name unclear? Ask what they call it or where it comes from.

3. **Reconstruct the full recipe** using the format defined by `recipes/recipe.schema.json`.

4. **Review with the user** — present the recipe and ask if anything is wrong or missing.

5. **Save** once confirmed, following the `/save-recipe` skill steps.

## Notes

- Be generous with estimates when quantities are missing — home cooks often cook by feel. State your assumptions clearly so the user can correct them.
- If the dish has a known name, use the canonical title (e.g. "Štrukli" not "that cheese pastry").
