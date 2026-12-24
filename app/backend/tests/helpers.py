"""Users, recipes, signed-in clients and connected apps for the tests."""

import base64
import hashlib
import io
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from PIL import Image

from cepi_api import auth, collection, db
from cepi_api.addresses import new_code
from cepi_api.config import get_settings
from cepi_api.google import GoogleClient, GoogleError, GoogleIdentity
from cepi_api.main import app
from cepi_api.models import (
    Household,
    HouseholdInvitation,
    Recipe,
    RecipeImage,
    RecipeIngredient,
    User,
)

# --- signing in with Google ---

ANA = GoogleIdentity(
    sub="google-sub-ana",
    email="ana@example.com",
    email_verified=True,
    name="Ana Kovač",
    picture="https://lh3.googleusercontent.com/a/ana",
)


class FakeGoogle(GoogleClient):
    """The real authorization URL; the code exchange returns `identity` (or raises `error`)."""

    def __init__(self) -> None:
        super().__init__("test-client-id.apps.googleusercontent.com", "test-client-secret")
        self.identity: GoogleIdentity = ANA
        self.error: GoogleError | None = None
        self.calls: list[dict[str, str]] = []

    def fetch_identity(self, *, code: str, code_verifier: str, redirect_uri: str) -> GoogleIdentity:
        self.calls.append(
            {"code": code, "code_verifier": code_verifier, "redirect_uri": redirect_uri}
        )
        if self.error:
            raise self.error
        return self.identity


# --- users and recipes ---


def make_user(email: str, language: str = "en") -> User:
    """Someone who may use CEPI: by ALLOWED_EMAILS, or else as if by an invite link."""
    allowed = email.lower() in get_settings().allowed_email_set
    with db._session_factory()() as s:
        user = User(
            let_in_at=None if allowed else datetime.now(UTC),
            google_sub=f"sub-{email}",
            email=email,
            name=email.split("@")[0],
            household=Household(),
            language=language,
        )
        s.add(user)
        s.commit()
        return user


def refusal(code: str, **values: object) -> dict:
    """What the app gets when CEPI doesn't do something."""
    return {"detail": {"code": code, "values": values}}


def make_lines(entries: list) -> list[RecipeIngredient]:
    """Rows from the API's shape: line objects and {"group": …, "items": […]} objects."""
    rows = []
    for entry in entries:
        for line in entry.get("items", [entry]):
            rows.append(RecipeIngredient(group_name=entry.get("group"), **line))
    return rows


def make_recipe(
    owner: User,
    name: str,
    *,
    title: str | None = None,
    language: str = "en",
    prep: int = 10,
    cook: int = 65,
    photo: tuple[str, bytes] | None = None,
    ingredients: list | None = None,
    instructions: list[str] | None = None,
    notes: list[str] | None = None,
    nutrition: dict[str, float] | None = None,
    meals: list[str] | None = None,
) -> Recipe:
    with db._session_factory()() as s:
        recipe = Recipe(
            owner_id=owner.id,
            code=new_code(),
            language=language,
            title=title or name.replace("-", " ").title(),
            description=f"About {name}.",
            servings=2,
            prep_minutes=prep,
            cook_minutes=cook,
            ingredients=make_lines(ingredients or [{"item": "pasta", "amount": 200, "unit": "g"}]),
            instructions=instructions or ["Cook it."],
            notes=notes or [],
            meals=meals or [],
            **(nutrition or {}),
        )
        if photo:
            recipe.image = RecipeImage(content_type=photo[0], data=photo[1])
        s.add(recipe)
        s.commit()
        return recipe


def signed_in_client(user: User) -> TestClient:
    with db._session_factory()() as s:
        token = auth.start_session(s, s.get_one(User, user.id))
        s.commit()
    client = TestClient(app)
    client.cookies.set(auth.SESSION_COOKIE, token)
    return client


def add_invitation(user: User, email: str) -> None:
    """An invitation for an email address: what a used link leaves, and older ones."""
    with db.new_session() as s:
        household_id = s.get_one(User, user.id).household_id
        s.add(HouseholdInvitation(household_id=household_id, email=email, invited_by_id=user.id))
        s.commit()


def token_of(link: str) -> str:
    page, _, token = link.partition("#")
    assert page == "http://localhost/invite" and len(token) >= 40
    return token


def household_link(user: User) -> str:
    """Makes a link into the user's household; returns its token."""
    made = signed_in_client(user).post("/api/household/links")
    assert made.status_code == 200, made.text
    return token_of(made.json()["link"])


def live_together(*people: User) -> None:
    """The first one sends the others a link, and they accept."""
    for person in people[1:]:
        guest = signed_in_client(person)
        used = guest.post("/api/invite-links/use", json={"token": household_link(people[0])})
        assert used.status_code == 200, used.text
        [invitation] = guest.get("/api/invitations").json()
        accepted = guest.post(f"/api/invitations/{invitation['id']}/accept")
        assert accepted.status_code == 200, accepted.text


def move_out(person: User, *, removed_by: User | None = None) -> None:
    client = signed_in_client(removed_by or person)
    assert client.delete(f"/api/household/members/{person.id}").status_code == 200


def at_once(*requests: Callable[[], object]) -> list:
    """Sends them at the same time; the answers are in the order of the requests."""
    barrier = threading.Barrier(len(requests))

    def run(request: Callable[[], object]) -> object:
        barrier.wait()
        return request()

    with ThreadPoolExecutor(len(requests)) as pool:
        return list(pool.map(run, requests))


# --- generated photos -----------------------------------------------------------------------------


def image_file(format: str = "PNG", colour: str = "red") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), colour).save(out, format)
    return out.getvalue()


class FakeImageModel:
    """Answers with `answer`, or raises it. Nothing is made before a test calls `work`."""

    def __init__(self) -> None:
        self.answer: bytes | Exception = image_file("JPEG", "green")
        self.requests: list[str] = []
        self.jobs: list[Callable[[], None]] = []

    def make_image(self, prompt: str) -> bytes:
        self.requests.append(prompt)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer

    def work(self) -> None:
        """Do what the background would have done by now."""
        while self.jobs:
            self.jobs.pop(0)()


# --- an app that connects, such as Claude Code ----------------------------------------------------

VERIFIER = "a-code-verifier-that-only-the-app-knows-0123456789"
CHALLENGE = base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest()).rstrip(b"=")
CALLBACK = "http://localhost:3118/callback"


def query_of(url: str) -> dict[str, str]:
    return {name: values[0] for name, values in parse_qs(urlsplit(url).query).items()}


def register(web: TestClient, *redirect_uris: str, name: str = "Claude Code") -> str:
    """Registers an app and returns its client id."""
    body = {"client_name": name, "redirect_uris": redirect_uris or (CALLBACK,)}
    response = web.post("/register", json=body)
    assert response.status_code == 201, response.text
    return response.json()["client_id"]


def authorize(web: TestClient, client_id: str, **changes: str | None):
    """What the browser gets when the app opens the authorize page."""
    params = {
        "client_id": client_id,
        "response_type": "code",
        "redirect_uri": CALLBACK,
        "code_challenge": CHALLENGE.decode(),
        "code_challenge_method": "S256",
        "state": "the-state",
        "resource": "http://localhost/mcp",
    } | changes
    return web.get("/authorize", params={k: v for k, v in params.items() if v is not None})


def answer(web: TestClient, user: User, client_id: str, *, allow: bool = True, **changes) -> str:
    """The user answers the question; returns the address the browser goes to."""
    location = authorize(web, client_id, **changes).headers["location"]
    assert location.startswith("http://localhost/connect?request="), location
    body = {"request": query_of(location)["request"], "allow": allow}
    response = signed_in_client(user).post("/api/connect", json=body)
    assert response.status_code == 200, response.text
    return response.json()["url"]


def exchange(web: TestClient, client_id: str, code: str, **changes: str | None):
    form = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "code": code,
        "redirect_uri": CALLBACK,
        "code_verifier": VERIFIER,
    } | changes
    return web.post("/token", data={k: v for k, v in form.items() if v is not None})


def refresh(web: TestClient, client_id: str, refresh_token: str):
    form = {
        "grant_type": "refresh_token",
        "client_id": client_id,
        "refresh_token": refresh_token,
    }
    return web.post("/token", data=form)


def connect(web: TestClient, user: User, client_id: str | None = None) -> dict[str, str]:
    """The whole sign-in; returns the tokens, and the client id with them."""
    client_id = client_id or register(web)
    response = exchange(web, client_id, query_of(answer(web, user, client_id))["code"])
    assert response.status_code == 200, response.text
    return response.json() | {"client_id": client_id}


def call_mcp(web: TestClient, access_token: str | None, method: str, params: dict | None = None):
    headers = {"Accept": "application/json, text/event-stream"}
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return web.post("/mcp", json=body, headers=headers)


def works(web: TestClient, access_token: str) -> bool:
    status = call_mcp(web, access_token, "tools/list").status_code
    assert status in (200, 401)
    return status == 200


# --- public recipes ---


def dish(key: str = "bean-stew", en: str = "Bean Stew", hr: str = "Varivo od graha") -> dict:
    def version(language: str, title: str, item: str, heading: str) -> dict:
        return {
            "language": language,
            "title": title,
            "servings": 4,
            "prep_minutes": 10,
            "cook_minutes": 40,
            "ingredients": [
                {"item": item, "amount": 400, "unit": "g"},
                {"group": heading, "items": [{"item": "sol" if language == "hr" else "salt"}]},
            ],
            "instructions": ["Cook it."],
            "notes": ["Keeps for three days."],
            "meals": ["lunch", "dinner"],
            "nutrition": {"calories": 300, "protein": 20, "carbs": 40, "fat": 6},
        }

    return {
        "key": key,
        "en": version("en", en, "bean", "To serve"),
        "hr": version("hr", hr, "grah", "Za posluživanje"),
    }


def publish(*dishes: dict) -> dict[str, int]:
    with db.new_session() as s:
        return dict(
            collection.import_dishes(s, [collection.PublicDish.model_validate(d) for d in dishes])
        )
