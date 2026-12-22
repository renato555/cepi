#!/usr/bin/env python3
"""Generate or edit an image with Google's Nano Banana (Gemini) image models.

    python3 generate.py "a serene Japanese garden at sunset"
    python3 generate.py "a poster that says FRESH BREAD" --model pro --ratio 3:4 --output poster.png
    python3 generate.py "add snow to this scene" --input photo.jpg --output snowy.jpg
    python3 generate.py "blend these into a product mockup" --input a.jpg --input b.jpg

Standard library only. The key comes from GEMINI_API_KEY, or else from this worktree's `.dev/env`.
Every image costs money; see references/models.md.
"""

import argparse
import base64
import json
import mimetypes
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"
MODELS = {
    "standard": "gemini-nano-banana-3",
    "pro": "gemini-3-pro-image",
}
OUTPUT_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
DEV_ENV = Path(__file__).resolve().parents[4] / ".dev" / "env"


def api_key() -> str:
    if key := os.environ.get("GEMINI_API_KEY"):
        return key
    if DEV_ENV.exists():
        for line in DEV_ENV.read_text().splitlines():
            if line.startswith("GEMINI_API_KEY=") and (key := line.partition("=")[2].strip()):
                return key
    sys.exit("GEMINI_API_KEY is not set. Get a key with billing: https://aistudio.google.com/apikey")


def image_part(path: Path) -> dict:
    return {
        "type": "image",
        "mime_type": mimetypes.guess_type(path.name)[0] or "image/jpeg",
        "data": base64.b64encode(path.read_bytes()).decode(),
    }


def generate(args: argparse.Namespace) -> None:
    mime_type = OUTPUT_TYPES.get(args.output.suffix.lower())
    if not mime_type:
        sys.exit("The output must be a .png or .jpg file.")
    image_format = {"type": "image", "image_size": args.size, "mime_type": mime_type}
    if args.ratio:
        image_format["aspect_ratio"] = args.ratio
    body = {
        "model": MODELS.get(args.model, args.model),
        "input": [{"type": "text", "text": args.prompt}, *map(image_part, args.input)],
        "response_format": image_format,
        "store": False,  # Google would otherwise keep the request and the image for weeks
    }
    request = urllib.request.Request(
        ENDPOINT,
        json.dumps(body).encode(),
        {
            "x-goog-api-key": api_key(),
            "Api-Revision": API_REVISION,
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            answer = json.load(response)
    except urllib.error.HTTPError as error:
        sys.exit(f"Google answered {error.code}: {error.read().decode(errors='replace')[:1000]}")
    except OSError as error:
        sys.exit(f"Google can't be reached: {error}")

    parts = [
        part
        for step in answer.get("steps") or []
        if step.get("type") == "model_output"
        for part in step.get("content") or []
    ]
    for part in parts:
        if part.get("type") == "image":
            args.output.write_bytes(base64.b64decode(part["data"]))
            print(f"Saved {args.output} ({body['model']})")
            return
    words = " ".join(part.get("text", "") for part in parts).strip()
    sys.exit(f"No image (status {answer.get('status')}). The model says: {words or 'nothing'}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("prompt")
    parser.add_argument("--output", type=Path, default=Path("output.png"), help=".png or .jpg")
    parser.add_argument("--model", default="standard", help="standard, pro, or a model id")
    parser.add_argument("--ratio", help="1:1, 2:3, 3:2, 3:4, 4:3, 4:5, 5:4, 9:16, 16:9, 21:9 …")
    parser.add_argument("--size", default="1K", help="1K, 2K or 4K; larger costs more")
    parser.add_argument(
        "--input", type=Path, action="append", default=[], help="an image to edit; repeatable"
    )
    generate(parser.parse_args())


if __name__ == "__main__":
    main()
