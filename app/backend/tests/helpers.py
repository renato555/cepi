"""Users, recipes and signed-in clients for the API tests."""

from fastapi.testclient import TestClient

from cepi_api import auth, db
from cepi_api.main import app
from cepi_api.models import Recipe, RecipeImage, RecipeIngredient, User


def make_user(email: str) -> User:
    with db._session_factory()() as s:
        user = User(google_sub=f"sub-{email}", email=email, name=email.split("@")[0])
        s.add(user)
        s.commit()
        return user


def make_lines(entries: list) -> list[RecipeIngredient]:
    """Rows from the API's shape: line objects and {"group": …, "items": […]} objects."""
    rows = []
    for entry in entries:
        for line in entry.get("items", [entry]):
            rows.append(RecipeIngredient(group_name=entry.get("group"), **line))
    return rows


def make_recipe(
    owner: User,
    slug: str,
    *,
    title: str | None = None,
    prep: int = 10,
    cook: int = 65,
    photo: tuple[str, bytes] | None = None,
    ingredients: list | None = None,
    instructions: list[str] | None = None,
    notes: list[str] | None = None,
) -> Recipe:
    with db._session_factory()() as s:
        recipe = Recipe(
            owner_id=owner.id,
            slug=slug,
            title=title or slug.replace("-", " ").title(),
            description=f"About {slug}.",
            servings=2,
            prep_minutes=prep,
            cook_minutes=cook,
            ingredients=make_lines(ingredients or [{"item": "pasta", "amount": 200, "unit": "g"}]),
            instructions=instructions or ["Cook it."],
            notes=notes or [],
        )
        if photo:
            recipe.image = RecipeImage(content_type=photo[0], data=photo[1])
        s.add(recipe)
        s.commit()
        return recipe


def signed_in_client(user: User) -> TestClient:
    with db._session_factory()() as s:
        token = auth.start_session(s, s.merge(user))
        s.commit()
    client = TestClient(app)
    client.cookies.set(auth.SESSION_COOKIE, token)
    return client
