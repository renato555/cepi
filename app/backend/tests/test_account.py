"""Deleting an account, and whom to write to."""

from fastapi.testclient import TestClient
from helpers import (
    add_invitation,
    connect,
    household_link,
    live_together,
    make_recipe,
    make_user,
    signed_in_client,
    works,
)
from sqlalchemy import func, select

from cepi_api import db
from cepi_api.auth import SESSION_COOKIE
from cepi_api.db import Base
from cepi_api.main import app
from cepi_api.models import Household, OAuthClient, Recipe, User

PHOTO = ("image/jpeg", b"a photo")


def rows() -> dict[str, int]:
    """How many each table has, without the empty ones."""
    with db.new_session() as s:
        counts = {
            name: s.scalar(select(func.count()).select_from(table)) or 0
            for name, table in Base.metadata.tables.items()
        }
    return {name: count for name, count in counts.items() if count}


def fill(user: User) -> None:
    """Something of most that CEPI keeps."""
    make_recipe(user, "stew", photo=PHOTO)
    client = signed_in_client(user)
    client.put("/api/preferences", json={"text": "- No coriander"})
    added = client.patch("/api/groceries", json={"to_buy": [{"name": "milk"}], "usual": ["milk"]})
    assert added.status_code == 200, added.text
    household_link(user)
    add_invitation(user, "someone@example.com")


def test_nothing_is_left_of_someone_who_lived_alone(web: TestClient, ana: User, ben: User) -> None:
    before = rows()
    cleo = make_user("Cleo@example.com")
    fill(cleo)
    add_invitation(ben, "cleo@example.com")
    token = connect(web, cleo)["access_token"]
    client = signed_in_client(cleo)

    answer = client.delete("/api/me")
    assert answer.status_code == 204
    assert answer.headers["set-cookie"].startswith(f'{SESSION_COOKIE}=""')
    # The app itself is nobody's.
    assert rows() == before | {OAuthClient.__tablename__: 1}
    assert not works(web, token)


def test_the_groceries_stay_with_who_is_left(ana: User, ben: User) -> None:
    live_together(ana, ben)
    fill(ana)
    make_recipe(ben, "pie")
    session = signed_in_client(ana)
    assert signed_in_client(ana).delete("/api/me").status_code == 204

    assert session.get("/api/me").status_code == 401
    bens = signed_in_client(ben)
    assert [item["name"] for item in bens.get("/api/groceries").json()["items"]] == ["milk"]
    assert [recipe["title"] for recipe in bens.get("/api/recipes").json()] == ["Pie"]
    household = bens.get("/api/household").json()
    assert len(household["members"]) == 1
    assert household["links"] == household["invitations"] == []


def test_only_someone_signed_in_deletes_and_only_themself(ana: User, ben: User) -> None:
    make_recipe(ana, "stew")
    assert TestClient(app).delete("/api/me").status_code == 401
    assert signed_in_client(ben).delete("/api/me").status_code == 204
    with db.new_session() as s:
        assert s.scalars(select(User.email)).all() == ["ana@example.com"]
        assert s.scalar(select(func.count()).select_from(Recipe)) == 1
        assert s.scalar(select(func.count()).select_from(Household)) == 1


def test_everyone_can_read_whom_to_write_to() -> None:
    assert TestClient(app).get("/api/contact").json() == {"email": "cepi@example.com"}
