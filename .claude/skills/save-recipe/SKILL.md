---
name: save-recipe
description: Save a recipe from the current conversation to the recipes/ folder in the standard JSON format. Finds the final agreed-upon recipe, formats it against the schema, derives the folder name, and writes the file. Use this when the user is happy with a recipe and wants to store it permanently.
allowed-tools: Read Write Glob
---

# Skill: /save-recipe — Save a Recipe to Storage

Save a recipe that was discussed or refined in the conversation to `recipes/` in the standard format.

## Process

1. **Find the recipe** — look in the current conversation for the final agreed-upon recipe.

2. **Ask for clarification** if it's unclear which recipe to save or if key details are missing.

3. **Format the recipe** according to `recipes/recipe.schema.json`. Required fields:
   - `title` — title case, specific (e.g. "Smoky Chicken with Greek Yogurt Fusilli")
   - `description` — one-line summary of the dish
   - `servings`, `prep_time`, `cook_time`
   - `tags` — 3–6 lowercase hyphenated tags
   - `ingredients` — list in order of use, with quantities in metric
   - `instructions` — one step per item, with sensory cues
   - `notes` — optional tips or substitutions

4. **Derive the folder name** — lowercase, hyphenated version of the title (e.g. `smoky-chicken-with-greek-yogurt-fusilli`).

5. **Write the file** to `recipes/<folder-name>/recipe.json`.

6. **Update `recipes/manifest.json`** — read the existing manifest, append a new entry for the saved recipe at the end of the `recipes` array, and write it back. The entry must include: `slug`, `title`, `description`, `tags`, `prep` (from `prep_time`), `cook` (from `cook_time`), `servings`, `image` (set to `"<folder-name>/image.jpg"` if an image exists, otherwise `null`), `emoji` (`null` unless no image — pick a fitting food emoji), `html` (`null`).

7. **Confirm** — show the user the saved file path and a summary of what was saved.

## Notes

- If a folder already exists for this recipe, ask the user before overwriting.
- Translations can be saved as `recipe.hr.json`, `recipe.de.json`, etc. — same schema, translated string values only (keys stay in English).
- The image (if generated) should be saved as `recipes/<folder-name>/image.jpg`.
