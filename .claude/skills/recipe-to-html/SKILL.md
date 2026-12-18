---
name: recipe-to-html
description: Export a recipe to a self-contained HTML page. Reads recipe.json and the recipe image, then runs recipe_to_html.py to produce a standalone HTML file saved next to the recipe. Use this when the user asks to generate an HTML page, export a recipe, or share a recipe as a webpage.
argument-hint: [recipe-name or path]
allowed-tools: Bash Glob Read
---

# Skill: /recipe-to-html — Export Recipe to HTML

Generate a self-contained HTML page for a recipe using the bundled `recipe_to_html.py` script.

## Process

1. **Find the recipe** — use `$ARGUMENTS` as the recipe name, or ask the user which recipe to export.

2. **Locate the files** in `recipes/<name>/`:
   - `recipe.json` — required
   - `image.png` / `image.jpg` / `image.webp` — optional but included if present

3. **Run the script**:
   ```bash
   # Without image
   python .claude/skills/recipe-to-html/recipe_to_html.py recipes/<name>/recipe.json

   # With image (produces a fully self-contained file with embedded image)
   python .claude/skills/recipe-to-html/recipe_to_html.py recipes/<name>/recipe.json recipes/<name>/image.jpg
   ```

   The output HTML is written to `recipes/<name>/recipe.html` by default.

4. **Update `recipes/manifest.json`** — find the entry whose `slug` matches the recipe folder name and set its `html` field to `"<folder-name>/recipe.html"`. Write the manifest back.

5. **Confirm** the output path to the user.

## Notes

- The generated HTML is fully self-contained — the image is embedded as a base64 data URI, so it can be shared as a single file.
- If no image exists for the recipe, run without the image argument. Offer to generate one with `/create-image` first if the user wants it included.
