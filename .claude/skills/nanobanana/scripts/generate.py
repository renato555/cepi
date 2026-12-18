#!/usr/bin/env python3
"""
Nano Banana image generator.

Usage:
    python generate.py "your prompt" [options]

Options:
    --output PATH       Output file path (default: output.png)
    --model MODEL       Model to use: flash (default) | pro | legacy
    --input IMAGE       Input image path for editing (optional)
    --input2 IMAGE      Second input image for fusion (optional)
    --input3 IMAGE      Third input image for fusion (optional)

Examples:
    python generate.py "a serene Japanese garden at sunset"
    python generate.py "add snow to this scene" --input photo.jpg --output snowy.png
    python generate.py "blend these into a product mockup" --input a.jpg --input2 b.jpg
    python generate.py "magazine cover with bold serif text" --model pro
"""
import os
import sys
import argparse

try:
    from google import genai
    from google.genai import types
except ImportError:
    print("❌ Missing dependency. Run: pip install google-genai")
    sys.exit(1)

try:
    import PIL.Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

MODELS = {
    "flash": "gemini-3.1-flash-image-preview",   # Nano Banana 2 — fast, high quality
    "pro":   "gemini-3-pro-image-preview",        # Nano Banana Pro — best text, complex instructions
    "legacy": "gemini-2.5-flash-image",           # Nano Banana — budget/legacy
}

def load_image(path):
    if not PIL_AVAILABLE:
        print("❌ PIL not available. Run: pip install Pillow")
        sys.exit(1)
    return PIL.Image.open(path)

def generate(prompt, output="output.png", model_key="flash", input_images=None):
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("❌ GEMINI_API_KEY not set. Get one at https://aistudio.google.com/apikey")
        print("   Then run: export GEMINI_API_KEY=your_key_here")
        sys.exit(1)

    model_id = MODELS.get(model_key, model_key)  # allow raw model ID too
    client = genai.Client(api_key=api_key)

    contents = [prompt]
    if input_images:
        for img_path in input_images:
            print(f"   Loading input image: {img_path}")
            contents.append(load_image(img_path))

    print(f"🍌 Generating with {model_id}...")
    print(f"   Prompt: {prompt[:80]}{'...' if len(prompt) > 80 else ''}")

    response = client.models.generate_content(
        model=model_id,
        contents=contents,
        config=types.GenerateContentConfig(
            response_modalities=["TEXT", "IMAGE"]
        )
    )

    saved = False
    for part in response.candidates[0].content.parts:
        if part.inline_data is not None:
            image_bytes = part.inline_data.data  # already raw bytes, not base64
            with open(output, "wb") as f:
                f.write(image_bytes)
            print(f"✅ Saved: {output}")
            saved = True
        elif part.text:
            print(f"   Model: {part.text}")

    if not saved:
        print("⚠️  No image was returned. The model may have declined the prompt.")
        sys.exit(1)

    return output


def main():
    parser = argparse.ArgumentParser(description="Nano Banana image generator")
    parser.add_argument("prompt", help="Text prompt describing the image")
    parser.add_argument("--output", default="output.png", help="Output file path")
    parser.add_argument("--model", default="flash", choices=list(MODELS.keys()), help="Model to use")
    parser.add_argument("--input", dest="input1", help="Input image for editing")
    parser.add_argument("--input2", help="Second input image for fusion")
    parser.add_argument("--input3", help="Third input image for fusion")
    args = parser.parse_args()

    inputs = [p for p in [args.input1, args.input2, args.input3] if p]
    generate(args.prompt, args.output, args.model, inputs or None)


if __name__ == "__main__":
    main()
