"""The Gemini client: what it sends, and how it reads the answers. Google is never called."""

import base64

import httpx2
import pytest

from cepi_api import config, gemini
from cepi_api.gemini import GeminiClient, ImageModelError, ImageModelUnavailable, ImageRefused

PICTURE = b"a picture"
THOUGHT = {"type": "thought", "signature": "a draft"}


def output(*parts: dict) -> dict:
    return {
        "status": "completed",
        "steps": [THOUGHT, {"type": "model_output", "content": list(parts)}],
    }


IMAGE = {
    "type": "image",
    "mime_type": "image/jpeg",
    "data": base64.b64encode(PICTURE).decode(),
}


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch):
    """Answers the next requests with what the test sets; keeps what was sent."""

    class Google:
        status = 200
        body: object = output(IMAGE)
        error: Exception | None = None
        sent: list[tuple[str, dict]] = []

    google = Google()
    google.sent = []

    def post(url: str, **options) -> httpx2.Response:
        google.sent.append((url, options))
        if google.error:
            raise google.error
        if isinstance(google.body, str):
            return httpx2.Response(google.status, text=google.body)
        return httpx2.Response(google.status, json=google.body)

    monkeypatch.setattr(httpx2, "post", post)
    return google


def make() -> bytes:
    return GeminiClient("the-key", "the-model").make_image("Draw soup")


def test_it_asks_for_one_small_4_3_picture_that_google_doesnt_keep(google) -> None:
    assert make() == PICTURE
    [(url, options)] = google.sent
    assert "the-key" not in url
    assert options["headers"]["x-goog-api-key"] == "the-key"
    body = options["json"]
    assert (body["model"], body["input"], body["store"]) == ("the-model", "Draw soup", False)
    assert body["response_format"]["aspect_ratio"] == "4:3"
    assert body["response_format"]["image_size"] == "1K"


@pytest.mark.parametrize("code", ["safety", "prohibited_content", "blocklist", "jailbreak"])
def test_a_blocked_request_is_a_refusal(google, code: str) -> None:
    google.status = 400
    google.body = {"error": {"code": code, "message": "Input blocked: about secret soup"}}
    with pytest.raises(ImageRefused) as refused:
        make()
    assert "secret" not in str(refused.value)


def test_an_answer_in_words_is_a_refusal(google) -> None:
    google.body = output({"type": "text", "text": "I'd rather not."})
    with pytest.raises(ImageRefused):
        make()


@pytest.mark.parametrize("status", [401, 403, 404, 429, 500, 503])
def test_key_billing_limits_and_outages_mean_unavailable(google, status: int) -> None:
    google.status = status
    google.body = "<html>not JSON</html>" if status == 503 else {"error": {"code": "x"}}
    with pytest.raises(ImageModelUnavailable, match=str(status)):
        make()


def test_no_connection_means_unavailable(google) -> None:
    google.error = httpx2.ReadTimeout("too slow")
    with pytest.raises(ImageModelUnavailable, match="ReadTimeout"):
        make()


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (400, {"error": {"code": "invalid_request", "message": "about secret soup"}}),
        (200, {"status": "failed"}),
        (200, "not JSON"),
        (200, ["unexpected"]),
        (200, output(IMAGE | {"data": "not base64!"})),
    ],
)
def test_other_answers_are_plain_failures(google, status: int, body: object) -> None:
    google.status, google.body = status, body
    with pytest.raises(ImageModelError) as error:
        make()
    assert not isinstance(error.value, ImageRefused | ImageModelUnavailable)
    assert "secret" not in str(error.value)


def test_the_model_is_a_setting_and_there_is_none_without_a_key(monkeypatch) -> None:
    assert gemini.get_image_model() is None
    monkeypatch.setenv("GEMINI_API_KEY", "a-key")
    monkeypatch.setenv("GEMINI_IMAGE_MODEL", "next-model")
    config.get_settings.cache_clear()
    try:
        model = gemini.get_image_model()
        assert model is not None
        assert model.model == "next-model"
    finally:
        monkeypatch.undo()
        config.get_settings.cache_clear()
