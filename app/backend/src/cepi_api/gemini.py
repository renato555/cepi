"""The image model: Google's Gemini API, through its Interactions endpoint.

`GeminiClient` is the only code that talks to it. `generation` gets it from `get_image_model`, so
tests replace that with a fake and never call Google.
"""

import base64
import binascii

import httpx2

from cepi_api.config import get_settings

ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"
# An image takes about ten seconds. `generation.GIVE_UP_AFTER` must stay longer than this.
TIMEOUT = httpx2.Timeout(180, connect=10)
# The codes of an HTTP 400 that mean "not this picture" (Google's page on safety settings).
REFUSALS = {"safety", "jailbreak", "prohibited_content", "blocklist"}


class ImageModelError(Exception):
    """There is no image. The message is for the log and has nothing of the request in it."""


class ImageRefused(ImageModelError):
    """The model won't make this picture."""


class ImageModelUnavailable(ImageModelError):
    """Google can't be reached, or doesn't serve us now: the key, billing, too many requests."""


class GeminiClient:
    def __init__(self, api_key: str, model: str) -> None:
        self._api_key = api_key
        self.model = model

    def make_image(self, prompt: str) -> bytes:
        """One 4:3 picture of about 1200 × 900 pixels, as an image file."""
        try:
            response = httpx2.post(
                ENDPOINT,
                headers={"x-goog-api-key": self._api_key, "Api-Revision": API_REVISION},
                json={
                    "model": self.model,
                    "input": prompt,
                    "response_format": {
                        "type": "image",
                        "aspect_ratio": "4:3",
                        "image_size": "1K",
                        "mime_type": "image/jpeg",
                    },
                    "store": False,  # Google would keep the request and the picture for weeks
                },
                timeout=TIMEOUT,
            )
        except httpx2.HTTPError as error:
            raise ImageModelUnavailable(f"unreachable: {type(error).__name__}") from None
        return _image(response)


def _image(response: httpx2.Response) -> bytes:
    try:
        body = response.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        body = {}

    if response.status_code != 200:
        error = body.get("error")
        code = error.get("code") if isinstance(error, dict) else None
        if response.status_code == 400 and code in REFUSALS:
            raise ImageRefused(f"refused: {code}")
        problem = f"answered {response.status_code}, code {code}"
        if response.status_code in (401, 403, 404, 429) or response.status_code >= 500:
            raise ImageModelUnavailable(problem)
        raise ImageModelError(problem)

    for step in body.get("steps") or []:
        if step.get("type") != "model_output":  # "thought" steps hold drafts
            continue
        for part in step.get("content") or []:
            if part.get("type") == "image" and part.get("data"):
                try:
                    return base64.b64decode(part["data"], validate=True)
                except binascii.Error:
                    raise ImageModelError("the image isn't valid base64") from None
    if body.get("status") == "completed":  # it answered in words instead
        raise ImageRefused("completed without an image")
    raise ImageModelError(f"no image, status {body.get('status')}")


def get_image_model() -> GeminiClient | None:
    """None without a key: then CEPI doesn't offer to generate photos."""
    settings = get_settings()
    if not settings.gemini_api_key:
        return None
    return GeminiClient(settings.gemini_api_key, settings.gemini_image_model)
