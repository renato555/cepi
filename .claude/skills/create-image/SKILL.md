---
name: create-image
description: Generate a photorealistic food photograph for a recipe using the nanobanana image generation skill. Reads the recipe, infers the finished dish appearance, generates the image, and saves it as image.jpg in the recipe folder. Use this when the user wants a photo for a stored or newly brainstormed recipe.
argument-hint: [recipe-name or path]
allowed-tools: Read Glob Write
---

# Skill: /create-image — Generate a Food Photo for a Recipe

Generate a photorealistic food photograph for a recipe and save it alongside the recipe file.

## Process

1. **Find the recipe** — read from `recipes/<name>/recipe.json` using `$ARGUMENTS` as the recipe name, or use the recipe being discussed in the current conversation.

2. **Interpret the dish** — read the ingredients and instructions to infer what the finished dish looks like: colors, textures, plating style, appropriate serving vessel.

3. **Generate the image** by invoking the `/nanobanana` skill with a detailed prompt constructed from the recipe. Follow these guidelines:

### Visual style
- Photorealistic food photography — not illustration or CGI
- Natural lighting, soft shadows
- Shallow depth of field (DSLR style)
- Highly appetizing, realistic textures

### Composition
- The finished dish is the hero
- Plate in an appropriate vessel (bowl, plate, board, jar)
- Minimal, tasteful setting: wooden table, stone counter, or neutral linen
- Optional: a few raw ingredients from the recipe placed naturally nearby

### Food accuracy
- Colors and textures must match the actual ingredients
- Plating consistent with the cuisine style

### Camera angle — choose the most appropriate:
- 45° dining angle
- Overhead flat lay
- Close-up macro food shot

### Restrictions
- No text, labels, watermarks, or recipe cards
- No people or hands
- Only the finished dish — no step-by-step scenes

4. **Save the image** as `recipes/<name>/image.jpg`. Re-encode it with Pillow so the file stays small:
   ```python
   import io
   from PIL import Image
   img = Image.open(io.BytesIO(part.inline_data.data)).convert("RGB")
   img.save(output_path, format="JPEG", quality=85, optimize=True, progressive=True)
   ```

5. **Confirm** the saved path to the user.
