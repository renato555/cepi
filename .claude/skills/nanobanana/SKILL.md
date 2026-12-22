---
name: nanobanana
description: Generate and edit images using Google's Nano Banana (Gemini image generation) API directly from Claude Code. Use this skill whenever the user wants to generate images, create AI art, do image editing, create illustrations, or produce any visual content using Nano Banana / Gemini image models. Trigger for phrases like "generate an image", "create a picture", "make an illustration", "edit this image", "use nano banana", or any request to visually produce or transform content. Always use this skill when image generation is needed in Claude Code — don't just describe how to do it, do it.
---

# Nano Banana: images with Gemini

`scripts/generate.py` makes or edits an image. It needs nothing but Python 3:

```bash
G=.claude/skills/nanobanana/scripts/generate.py

python3 $G "a serene Japanese garden at sunset" --output garden.png
python3 $G "a poster that says FRESH BREAD" --model pro --ratio 3:4 --output poster.png
python3 $G "add snow to this scene" --input photo.jpg --output snowy.jpg
python3 $G "blend these into a product mockup" --input a.jpg --input b.jpg --output mockup.png
```

The key comes from `GEMINI_API_KEY`, or else from the worktree's `.dev/env` (`/dev-start` copies it
there). Never print it. Look at the image with the Read tool before showing it to the user.

A photo for a recipe saved in CEPI is not made with this skill but in the app (**Generate photo**) or
with the CEPI MCP's `generate_photo`.

## Cost

There is no free tier: the key's project needs billing. With the standard model an image costs about
$0.034 at 1K; Pro and larger sizes cost several times as much. Make one image, look at it, and only
then make more. Models, sizes and prices: `references/models.md`.

## Options

- `--model`: `standard` (default), or `pro` for readable text in the image and layered instructions.
  Any model id works too.
- `--ratio`: `4:3`, `1:1`, `16:9`, `9:16` and so on. Use it instead of writing the ratio in the prompt.
- `--size`: `1K` (default), `2K` or `4K`, with a capital K.
- `--input`: an image to edit or to combine; repeat it for several.

## Prompts

- Say what is in the picture, then style, light, composition and mood.
- Name what must not be there ("no text, no people").
- To refine an image, give it back with `--input` and say what to change.

## When it fails

| Message | Meaning |
|---|---|
| `GEMINI_API_KEY is not set` | No key in the environment or in `.dev/env` |
| `Google answered 400` with code `safety`, `prohibited_content`, `blocklist` or `jailbreak` | Refused; change the prompt |
| `Google answered 400` with code `invalid_request` | An option isn't supported; the message lists the values |
| `Google answered 403` or `429` | The key, billing or the rate limit |
| `Google answered 404` | The model is retired; see `references/models.md` |
| `No image …` | The model answered in words, usually a refusal |

## Calling the API from code

`POST https://generativelanguage.googleapis.com/v1beta/interactions` with the key in the
`x-goog-api-key` header; the script shows the whole request. The image is base64 in
`steps[] (type model_output) → content[] (type image) → data`. CEPI's own client is
`app/backend/src/cepi_api/gemini.py`.
