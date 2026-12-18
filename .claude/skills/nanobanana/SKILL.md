---
name: nanobanana
description: Generate and edit images using Google's Nano Banana (Gemini image generation) API directly from Claude Code. Use this skill whenever the user wants to generate images, create AI art, do image editing, create illustrations, or produce any visual content using Nano Banana / Gemini image models. Trigger for phrases like "generate an image", "create a picture", "make an illustration", "edit this image", "use nano banana", or any request to visually produce or transform content. Always use this skill when image generation is needed in Claude Code — don't just describe how to do it, do it.
---

# Nano Banana Image Generation Skill

## Prerequisites

```bash
pip install google-genai Pillow
export GEMINI_API_KEY=your_key_here   # get one at https://aistudio.google.com/apikey
```

## Quickstart — Use the Script

The skill includes a ready-to-run script at `scripts/generate.py`. Copy it into the user's project or run it directly:

```bash
# Text-to-image
python scripts/generate.py "a serene Japanese garden at sunset"

# With custom output path and model
python scripts/generate.py "magazine cover with bold serif title" --model pro --output cover.png

# Image editing
python scripts/generate.py "add snow to this scene" --input photo.jpg --output snowy.png

# Multi-image fusion (up to 3 inputs via CLI, up to 8 via API)
python scripts/generate.py "blend into a product mockup" --input a.jpg --input2 b.jpg
```

**Script model options:** `flash` (default, Nano Banana 2), `pro` (Nano Banana Pro), `legacy`

---

## Inline API Usage

For cases where you need the image bytes in-process rather than writing a file:

```python
import os, io
from PIL import Image
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

response = client.models.generate_content(
    model="gemini-3.1-flash-image-preview",   # or "gemini-3-pro-image-preview" for Pro
    contents="A photorealistic hummingbird hovering near a red flower, macro lens",
    config=types.GenerateContentConfig(
        response_modalities=["TEXT", "IMAGE"]
    )
)

for part in response.candidates[0].content.parts:
    if part.inline_data is not None:
        # API returns JPEG bytes — convert to PNG so the file matches its extension
        img = Image.open(io.BytesIO(part.inline_data.data))
        img.save("output.png", format="PNG")
    elif part.text:
        print(part.text)   # model's explanation or refusal reason
```

### Image Editing

```python
import PIL.Image

image = PIL.Image.open("source.jpg")

response = client.models.generate_content(
    model="gemini-3.1-flash-image-preview",
    contents=["Change the sky to a dramatic sunset with orange and purple clouds", image],
    config=types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"])
)
```

---

## Choosing a Model

- **Default**: use `gemini-3.1-flash-image-preview` (Nano Banana 2) — fast, high quality, high rate limits
- **Use Pro** (`gemini-3-pro-image-preview`) when: text must be readable in the image, the prompt is complex/layered, or the user asks for "professional" / "high fidelity" output

→ Read `references/models.md` for full model comparison, rate limits, and pricing.

---

## Tips

- **Aspect ratio**: Specify in the prompt — "16:9 landscape", "square 1:1", "9:16 portrait"
- **Text in images**: Always use Nano Banana Pro; Flash struggles with readable text
- **Iteration**: Send the generated image back with a follow-up instruction to refine it
- **No image returned**: Check `part.text` — the model will explain why it declined

## Common Errors

| Error | Fix |
|---|---|
| `GEMINI_API_KEY not set` | `export GEMINI_API_KEY=your_key` |
| `ModuleNotFoundError: google.genai` | `pip install google-genai` |
| `ModuleNotFoundError: PIL` | `pip install Pillow` |
| Rate limit hit | Switch to `flash` model, or wait — Pro has much lower rate limits |

# Nano Banana Image Generation Skill

Generate and edit images using Google's Nano Banana models (Gemini 3.1 Flash Image and Gemini 3 Pro Image) directly from Claude Code.

## Models

| Model Name | API Model ID | Use When |
|---|---|---|
| **Nano Banana 2** | `gemini-3.1-flash-image-preview` | Default. Fast, high-quality, 4K-ready. Good for most tasks. |
| **Nano Banana Pro** | `gemini-3-pro-image-preview` | Complex instructions, precision text in images, professional assets. |
| **Nano Banana** | `gemini-2.5-flash-image` | Budget/legacy. Use Nano Banana 2 instead when possible. |

## Prerequisites

- Python + `google-genai` package: `pip install google-genai`
- `GEMINI_API_KEY` environment variable set (get one at https://aistudio.google.com/apikey)

## Core Workflow

### 1. Text-to-Image Generation

```python
import os, io
from PIL import Image
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

response = client.models.generate_content(
    model="gemini-3.1-flash-image-preview",
    contents="A serene Japanese garden with cherry blossoms at sunset",
    config=types.GenerateContentConfig(
        response_modalities=["TEXT", "IMAGE"]
    )
)

# Save the generated image — convert to PNG (API returns JPEG bytes)
for part in response.candidates[0].content.parts:
    if part.inline_data is not None:
        Image.open(io.BytesIO(part.inline_data.data)).save("output.png", format="PNG")
        print("Image saved to output.png")
    elif part.text:
        print(part.text)
```

### 2. Image Editing (Image-to-Image)

```python
import PIL.Image
from google import genai
from google.genai import types

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

# Load the source image
image = PIL.Image.open("source.jpg")

response = client.models.generate_content(
    model="gemini-3.1-flash-image-preview",
    contents=[
        "Change the sky to a dramatic sunset with orange and purple clouds",
        image,
    ],
    config=types.GenerateContentConfig(
        response_modalities=["TEXT", "IMAGE"]
    )
)

for part in response.candidates[0].content.parts:
    if part.inline_data is not None:
        Image.open(io.BytesIO(part.inline_data.data)).save("edited.png", format="PNG")
```

### 3. Multi-Image Fusion (up to 8 images)

```python
images = [PIL.Image.open(f) for f in ["img1.jpg", "img2.jpg", "img3.jpg"]]

response = client.models.generate_content(
    model="gemini-3.1-flash-image-preview",
    contents=[
        "Blend these three images into a single cohesive product mockup",
        *images,
    ],
    config=types.GenerateContentConfig(
        response_modalities=["TEXT", "IMAGE"]
    )
)
```

## Helper Script

For quick generation from the command line, write this to `generate.py` and run it:

```python
#!/usr/bin/env python3
"""Quick Nano Banana image generator. Usage: python generate.py "your prompt" [output.png]"""
import os, sys, io
from PIL import Image
from google import genai
from google.genai import types

def generate(prompt: str, output: str = "output.png", model: str = "gemini-3.1-flash-image-preview"):
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(response_modalities=["TEXT", "IMAGE"])
    )
    for part in response.candidates[0].content.parts:
        if part.inline_data is not None:
            # API returns JPEG bytes — convert to PNG so file matches its extension
            Image.open(io.BytesIO(part.inline_data.data)).save(output, format="PNG")
            print(f"✅ Saved: {output}")
            return output
        elif part.text:
            print(part.text)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python generate.py 'your prompt' [output.png]")
        sys.exit(1)
    prompt = sys.argv[1]
    output = sys.argv[2] if len(sys.argv) > 2 else "output.png"
    generate(prompt, output)
```

## Response Handling

Responses contain a mix of text and image parts. Always iterate through all parts:

```python
for part in response.candidates[0].content.parts:
    if part.inline_data is not None:
        # part.inline_data.data is raw bytes (JPEG) — convert to PNG via Pillow
        Image.open(io.BytesIO(part.inline_data.data)).save("output.png", format="PNG")
    elif part.text:
        # This is explanatory text from the model
        print(part.text)
```

## Tips for Good Results

- **Be specific**: Include style, lighting, composition, and mood in prompts
- **For text in images**: Use Nano Banana Pro — it has much better text rendering
- **For speed**: Use Nano Banana 2 (`gemini-3.1-flash-image-preview`)
- **Aspect ratios**: Mention them in the prompt ("16:9 landscape", "square 1:1", "portrait")
- **Iterative editing**: Send back the generated image with a follow-up instruction to refine it
- **Commercial use**: All generated images include a SynthID watermark and have commercial licensing

## Common Errors

| Error | Fix |
|---|---|
| `GEMINI_API_KEY not set` | `export GEMINI_API_KEY=your_key_here` |
| `ModuleNotFoundError: google.genai` | `pip install google-genai` |
| No image in response | The model may have refused the prompt — check `part.text` for the reason |
| Rate limit errors | Switch to Nano Banana 2 (Flash) which has higher rate limits than Pro |
| Corrupt/tiny image saved (~356 bytes, wrong magic bytes) | Do not call `base64.b64decode()` on `part.inline_data.data` — it is already raw bytes. Write it directly. |
| `429 RESOURCE_EXHAUSTED` with `limit: 0` | Image generation models are not on the free tier. Enable billing in Google Cloud Console for the project linked to your API key. |
