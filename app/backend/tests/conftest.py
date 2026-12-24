"""Point the app at the environment's test database and migrate it before any test runs.

Tests also get fixed, fake Google settings (environment variables win over `.dev/env`), so they
never depend on, or use, the real Google client secret. There is no Gemini key: tests of generated
photos use the `image_model` fixture's fake.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from helpers import FakeGoogle, FakeImageModel, make_user
from sqlalchemy import text

from cepi_api import config, db, gemini, generation, limits
from cepi_api.google import get_google
from cepi_api.main import app
from cepi_api.models import User

BACKEND_DIR = Path(__file__).resolve().parents[1]

TEST_SETTINGS = {
    "CEPI_PUBLIC_URL": "http://localhost",
    "GOOGLE_CLIENT_ID": "test-client-id.apps.googleusercontent.com",
    "GOOGLE_CLIENT_SECRET": "test-client-secret",
    "SESSION_SECRET": "test-session-secret",
    "ALLOWED_EMAILS": "Ana@Example.com, ben@example.com",
    "RECIPE_PUBLISHERS": "ANA@example.com",
    "CONTACT_EMAIL": "cepi@example.com",
    "GEMINI_API_KEY": "",
    "PHOTOS_PER_MONTH": "30",
}


def _use_test_database() -> str:
    settings = config.Settings()
    url = settings.test_database_url
    if not url:
        pytest.exit("TEST_DATABASE_URL is not set. Run /dev-start in this worktree first.", 2)
    if url == settings.database_url:
        pytest.exit("TEST_DATABASE_URL must differ from DATABASE_URL.", 2)
    os.environ["DATABASE_URL"] = url
    os.environ.update(TEST_SETTINGS)
    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    db._session_factory.cache_clear()
    return url


TEST_DATABASE_URL = _use_test_database()


@pytest.fixture(scope="session")
def alembic_cfg() -> Config:
    """Alembic pointed at the test database."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    return cfg


@pytest.fixture(scope="session", autouse=True)
def migrated_database(alembic_cfg: Config) -> None:
    command.upgrade(alembic_cfg, "head")


@pytest.fixture(autouse=True)
def clean_tables() -> Iterator[None]:
    """Each test starts from empty tables."""
    yield
    with db.get_engine().begin() as connection:
        connection.execute(text("TRUNCATE households, users, recipes, oauth_clients CASCADE"))


@pytest.fixture(autouse=True)
def fresh_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Nobody has done anything yet, and nobody was warned."""
    for limit in limits.ALL:
        limit.reset()
    monkeypatch.setattr(limits, "_warned", False)


@pytest.fixture
def ana() -> User:
    return make_user("ana@example.com")


@pytest.fixture
def ben() -> User:
    return make_user("ben@example.com")


@pytest.fixture
def image_model(monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeImageModel]:
    """A CEPI that can generate photos, with a fake in place of Gemini. Ask for it before `web`."""
    fake = FakeImageModel()
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    config.get_settings.cache_clear()
    monkeypatch.setattr(gemini, "get_image_model", lambda: fake)
    monkeypatch.setattr(generation, "_in_background", fake.jobs.append)
    yield fake
    config.get_settings.cache_clear()


@pytest.fixture
def google() -> Iterator[FakeGoogle]:
    fake = FakeGoogle()
    app.dependency_overrides[get_google] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


@pytest.fixture
def allowlist() -> Iterator[None]:
    """Lets a test change who is in ALLOWED_EMAILS."""
    settings = config.get_settings()
    before = settings.allowed_emails
    yield
    settings.allowed_emails = before


@pytest.fixture
def web() -> Iterator[TestClient]:
    """The backend as it runs, MCP included, for a caller that isn't signed in."""
    with TestClient(app, base_url="http://localhost", follow_redirects=False) as client:
        yield client
