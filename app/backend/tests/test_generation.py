"""Generated photos through the API: state, quota, and what must never happen."""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest
from helpers import (
    FakeImageModel,
    image_file,
    live_together,
    make_recipe,
    refusal,
    signed_in_client,
)
from sqlalchemy import func, select, update

from cepi_api import config, db, generation, saving
from cepi_api.gemini import ImageModelError, ImageModelUnavailable, ImageRefused
from cepi_api.models import PhotoGeneration, Recipe, RecipeImage, User

SOUP = {
    "language": "en",
    "title": "Secret Soup",
    "ingredients": [
        {"item": "lentil", "amount": 200, "amount_max": 250, "unit": "g"},
        {"group": "To serve", "items": [{"item": "yoghurt", "note": "thick", "optional": True}]},
        {"item": "salt"},
    ],
    "instructions": ["Simmer the lentils.", "Blend."],
    "notes": ["A note for the cook."],
}


def soup(owner: User, name: str = "soup", **changes) -> Recipe:
    return make_recipe(owner, name, **(SOUP | changes))


def generate(client, recipe: Recipe, **body):
    return client.post(f"/api/recipes/{recipe.id}/image/generate", json=body)


def shown(client, recipe: Recipe) -> dict:
    return client.get(f"/api/recipes/{recipe.address}").json()


def count_tries(**where) -> int:
    with db.new_session() as s:
        return s.scalar(select(func.count()).select_from(PhotoGeneration).filter_by(**where))


def add_tries(owner: User, number: int, *, status: str = "done", at: datetime | None = None):
    with db.new_session() as s:
        for _ in range(number):
            s.add(
                PhotoGeneration(user_id=owner.id, status=status, started_at=at or datetime.now(UTC))
            )
        s.commit()


def set_quota(monkeypatch: pytest.MonkeyPatch, photos: int) -> None:
    monkeypatch.setenv("PHOTOS_PER_MONTH", str(photos))
    config.get_settings.cache_clear()


# --- the way it should go -------------------------------------------------------------------------


def test_a_photo_is_made_in_the_background(ana: User, image_model: FakeImageModel) -> None:
    client, recipe = signed_in_client(ana), soup(ana)
    before = shown(client, recipe)["photo_generation"]
    assert (before["state"], before["problem"]) == ("none", None)
    assert (before["left"], before["per_month"]) == (30, 30)
    assert datetime.fromisoformat(before["new_on"]).day == 1
    assert before["new_on"] > datetime.now(UTC).date().isoformat()

    response = generate(client, recipe)
    assert response.status_code == 202
    assert response.json()["photo_generation"]["state"] == "running"
    assert image_model.requests == []  # answered before the model was asked
    reloaded = shown(client, recipe)
    assert reloaded["image_url"] is None
    assert reloaded["photo_generation"]["state"] == "running"
    assert reloaded["photo_generation"]["left"] == 29

    image_model.work()
    done = shown(client, recipe)
    assert (done["photo_generation"]["state"], done["photo_generation"]["left"]) == ("none", 29)
    photo = client.get(done["image_url"])
    assert photo.headers["content-type"] == "image/jpeg"
    assert client.get("/api/recipes").json()[0]["image_url"] == done["image_url"]


def test_the_real_background_doesnt_block(ana: User, image_model, monkeypatch) -> None:
    monkeypatch.undo()  # the real thread
    monkeypatch.setattr(generation.gemini, "get_image_model", lambda: image_model)
    google_answers = threading.Event()
    picture = image_model.make_image
    image_model.make_image = lambda prompt: google_answers.wait(10) and picture(prompt)

    client, recipe = signed_in_client(ana), soup(ana)
    assert generate(client, recipe).json()["photo_generation"]["state"] == "running"
    google_answers.set()
    for _ in range(100):
        if count_tries(status="done"):
            break
        time.sleep(0.05)
    assert shown(client, recipe)["image_url"]


def test_the_model_gets_the_recipe_the_style_and_the_wish(ana, image_model) -> None:
    client, recipe = signed_in_client(ana), soup(ana)
    assert generate(client, recipe, wish="  in a blue bowl ").status_code == 202
    image_model.work()
    [request] = image_model.requests
    assert "Photorealistic" in request
    assert "Secret Soup\nAbout soup." in request
    assert "- 200–250 g lentil\nTo serve:\n- yoghurt, thick (optional)\nAlso:\n- salt" in request
    assert "1. Simmer the lentils.\n2. Blend." in request
    assert "<wish>\nin a blue bowl\n</wish>" in request
    for private in ("ana", "example.com", str(ana.id), "A note for the cook"):
        assert private not in request

    client.delete(f"/api/recipes/{recipe.id}/image")
    generate(client, recipe)
    image_model.work()
    assert "wish" not in image_model.requests[1]


def test_a_croatian_recipe_is_asked_for_in_the_same_way(ana: User, image_model) -> None:
    client = signed_in_client(ana)
    lines = [{"item": "leća", "amount": 200, "unit": "g"}, {"item": "češnjak", "note": "zgnječen"}]
    for recipe in (soup(ana), soup(ana, title="Čobanac", language="hr", ingredients=lines)):
        generate(client, recipe)
    image_model.work()
    english, croatian = image_model.requests
    assert "Croatian" not in english
    assert "written in Croatian. That says nothing about the cuisine" in croatian
    assert "- 200 g leća" in croatian and "- češnjak, zgnječen" in croatian
    assert "Photorealistic" in croatian


def test_a_wish_is_short(ana: User, image_model) -> None:
    client, recipe = signed_in_client(ana), soup(ana)
    for wrong in ("x" * 301, "null \x00 character"):
        assert generate(client, recipe, wish=wrong).status_code == 422
    assert count_tries() == 0


# --- refused --------------------------------------------------------------------------------------


def test_a_recipe_with_a_photo_is_refused(ana: User, image_model) -> None:
    client = signed_in_client(ana)
    recipe = soup(ana, photo=("image/jpeg", b"mine"))
    # The edit form offers one for after the photo is removed.
    assert shown(client, recipe)["photo_generation"]["left"] == 30
    response = generate(client, recipe)
    assert response.status_code == 409
    assert response.json() == refusal("has_photo")
    assert image_model.jobs == []
    assert count_tries() == 0


def test_only_the_owner_can_generate(ana: User, ben: User, image_model) -> None:
    recipe = soup(ana)
    response = generate(signed_in_client(ben), recipe)
    assert (response.status_code, response.json()) == (404, {"detail": "Not found"})
    missing = signed_in_client(ben).post("/api/recipes/nonsense/image/generate", json={})
    assert (missing.status_code, missing.json()) == (404, {"detail": "Not found"})
    assert image_model.jobs == []
    assert count_tries() == 0


def test_whoever_else_reads_it_sees_and_starts_nothing(
    ana: User, ben: User, web, image_model
) -> None:
    """The state and the quota are the owner's own business, also while a photo is being made."""
    owner, reader, recipe = signed_in_client(ana), signed_in_client(ben), soup(ana)
    sharing = f"/api/recipes/{recipe.id}/sharing"
    live_together(ana, ben)
    link = owner.post(f"{sharing}/link").json()["link"].replace("http://localhost", "/api")

    def check() -> None:
        for_reader = shown(reader, recipe)
        assert for_reader["mine"] is False
        assert for_reader["photo_generation"] is None
        public = web.get(link)
        assert public.status_code == 200
        assert "photo_generation" not in public.json()

    check()
    assert generate(reader, recipe).status_code == 404
    assert image_model.jobs == []

    generate(owner, recipe)
    check()
    assert shown(owner, recipe)["photo_generation"]["state"] == "running"
    image_model.work()
    assert shown(reader, recipe)["image_url"]
    assert web.get(link).json()["image_url"]


def test_a_copy_takes_the_photo_but_nobodys_quota(ana: User, ben: User, image_model) -> None:
    owner, reader, recipe = signed_in_client(ana), signed_in_client(ben), soup(ana)
    live_together(ana, ben)
    before = reader.post(f"/api/recipes/{recipe.id}/copy").json()
    generate(owner, recipe)
    image_model.work()

    after = reader.post(f"/api/recipes/{recipe.id}/copy").json()

    assert after["image_url"]
    assert after["photo_generation"]["left"] == 30
    # The copy from before the photo is ben's own: he can generate one, from his own quota.
    assert (before["image_url"], before["photo_generation"]["left"]) == (None, 30)
    with db.new_session() as s:
        assert generation.photos_left(s, ana.id) == 29
        assert generation.photos_left(s, ben.id) == 30


def test_it_needs_a_session(web, ana: User) -> None:
    assert generate(web, soup(ana)).status_code == 401


def test_one_at_a_time_per_recipe(ana: User, image_model) -> None:
    client, recipe = signed_in_client(ana), soup(ana)
    generate(client, recipe)
    again = generate(client, recipe)
    assert again.status_code == 409
    assert again.json() == refusal("photo_being_made")
    assert len(image_model.jobs) == 1


def test_without_a_key_nothing_is_offered_and_the_rest_works(ana: User) -> None:
    client, recipe = signed_in_client(ana), soup(ana)
    assert shown(client, recipe)["photo_generation"] is None
    assert generate(client, recipe).status_code == 503
    assert count_tries() == 0
    upload = client.put(f"/api/recipes/{recipe.id}/image", content=image_file())
    assert upload.status_code == 204
    assert shown(client, recipe)["image_url"]


# --- the quota ------------------------------------------------------------------------------------


def test_a_used_up_quota_sends_nothing_and_says_when_there_is_more(ana, image_model) -> None:
    client, recipe = signed_in_client(ana), soup(ana)
    add_tries(ana, 30)
    info = shown(client, recipe)["photo_generation"]
    assert (info["state"], info["left"]) == ("none", 0)

    response = generate(client, recipe)
    assert response.status_code == 429
    assert response.json() == refusal("photos_used_up", per_month=30, new_on=info["new_on"])
    image_model.work()
    assert image_model.requests == []
    upload = client.put(f"/api/recipes/{recipe.id}/image", content=image_file())
    assert upload.status_code == 204


def test_what_counts(ana: User, ben: User, image_model) -> None:
    now = datetime.now(UTC)
    this_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    add_tries(ana, 1, at=this_month)
    add_tries(ana, 2, at=this_month - timedelta(seconds=1))  # last month
    add_tries(ana, 4, status="failed")
    add_tries(ana, 8, status="running", at=now - generation.GIVE_UP_AFTER)  # interrupted
    add_tries(ben, 16)
    add_tries(ana, 1, status="running", at=now)
    with db.new_session() as s:
        assert generation.photos_left(s, ana.id) == 28


@pytest.mark.parametrize(
    ("now", "next_month"),
    [("2026-12-31T23:59:59", "2027-01-01"), ("2027-01-31T12:00:00", "2027-02-01")],
)
def test_the_next_month(now: str, next_month: str) -> None:
    start, new_on = generation._month(datetime.fromisoformat(now).replace(tzinfo=UTC))
    assert start.isoformat() == f"{now[:7]}-01T00:00:00+00:00"
    assert new_on.isoformat() == next_month


def test_removing_photo_or_recipe_gives_nothing_back(ana: User, image_model) -> None:
    client, kept, deleted = signed_in_client(ana), soup(ana), soup(ana, "deleted")
    for recipe in (kept, deleted):
        generate(client, recipe)
    image_model.work()
    client.delete(f"/api/recipes/{kept.id}/image")
    client.delete(f"/api/recipes/{deleted.id}")
    info = shown(client, kept)["photo_generation"]
    assert (info["state"], info["left"]) == ("none", 28)


def start_together(starts: list[tuple[User, Recipe]]) -> list[bool]:
    """Starts them all at the same moment; says which ones worked."""
    barrier = threading.Barrier(len(starts))

    def start(owner: User, recipe: Recipe) -> bool:
        with db.new_session() as s:
            barrier.wait()
            try:
                generation.start(s, owner.id, recipe.id)
            except generation.GenerationRefused:
                return False
            return True

    with ThreadPoolExecutor(len(starts)) as pool:
        return list(pool.map(lambda pair: start(*pair), starts))


def test_parallel_starts_cant_go_over_the_quota(ana: User, image_model, monkeypatch) -> None:
    set_quota(monkeypatch, 3)
    recipes = [soup(ana, f"soup-{n}") for n in range(8)]
    assert sum(start_together([(ana, recipe) for recipe in recipes])) == 3
    assert len(image_model.jobs) == 3
    image_model.work()
    assert count_tries(status="done") == 3
    with db.new_session() as s:
        assert generation.photos_left(s, ana.id) == 0


def test_parallel_starts_for_one_recipe_make_one_photo(ana: User, image_model) -> None:
    recipe = soup(ana)
    assert sum(start_together([(ana, recipe)] * 6)) == 1
    assert len(image_model.jobs) == 1


# --- when it goes wrong ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (ImageRefused("refused: safety"), "refused"),
        (ImageModelUnavailable("answered 429"), "unavailable"),
        (ImageModelError("answered 400"), "failed"),
        (b"not an image", "failed"),
        (RuntimeError("quotes the Secret Soup"), "failed"),
    ],
    ids=["refused", "unavailable", "error", "not an image", "bug"],
)
def test_a_failure_is_shown_doesnt_count_and_can_be_retried(
    ana: User, image_model, caplog, answer, problem: str
) -> None:
    caplog.set_level(logging.DEBUG)
    client, recipe = signed_in_client(ana), soup(ana)
    picture, image_model.answer = image_model.answer, answer
    generate(client, recipe, wish="a hidden wish")
    image_model.work()

    failed = shown(client, recipe)
    assert failed["image_url"] is None
    assert failed["photo_generation"]["state"] == "failed"
    assert failed["photo_generation"]["problem"] == problem
    assert failed["photo_generation"]["left"] == 30
    assert "Photo generation" in caplog.text
    assert "Secret" not in caplog.text
    assert "hidden" not in caplog.text

    image_model.answer = picture
    assert generate(client, recipe).json()["photo_generation"]["state"] == "running"
    image_model.work()
    assert shown(client, recipe)["image_url"]


def test_an_interrupted_generation_counts_as_failed_after_a_while(ana, image_model) -> None:
    client, recipe = signed_in_client(ana), soup(ana)
    generate(client, recipe)
    image_model.jobs.clear()  # the backend stopped
    with db.new_session() as s:
        s.execute(
            update(PhotoGeneration).values(
                started_at=PhotoGeneration.started_at - generation.GIVE_UP_AFTER
            )
        )
        s.commit()
    info = shown(client, recipe)["photo_generation"]
    assert (info["state"], info["left"]) == ("failed", 30)
    assert info["problem"] == "interrupted"

    assert generate(client, recipe).status_code == 202
    image_model.work()
    assert shown(client, recipe)["image_url"]


def test_a_photo_added_in_the_meantime_stays(ana: User, image_model) -> None:
    client, recipe = signed_in_client(ana), soup(ana)
    generate(client, recipe)
    client.put(f"/api/recipes/{recipe.id}/image", content=image_file(colour="blue"))
    mine = shown(client, recipe)
    photo = client.get(mine["image_url"]).content

    image_model.work()
    after = shown(client, recipe)
    assert after["image_url"] == mine["image_url"]
    assert client.get(after["image_url"]).content == photo
    assert count_tries(status="done") == 1  # delivered, so it counts


def test_a_recipe_deleted_in_the_meantime(ana: User, image_model) -> None:
    client, recipe = signed_in_client(ana), soup(ana)
    generate(client, recipe)
    client.delete(f"/api/recipes/{recipe.id}")
    image_model.work()
    assert count_tries(status="done", recipe_id=None) == 1
    with db.new_session() as s:
        assert s.scalar(select(func.count()).select_from(RecipeImage)) == 0


def test_add_photo_never_overwrites(ana: User) -> None:
    recipe = soup(ana)
    with db.new_session() as s:
        assert saving.add_photo(s, ana.id, recipe.id, image_file(colour="blue")) is True
        first = s.scalar(select(RecipeImage.data))
        assert saving.add_photo(s, ana.id, recipe.id, image_file(colour="red")) is False
        assert s.scalar(select(RecipeImage.data)) == first
