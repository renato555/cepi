"""Settings, read from environment variables.

In development, `.claude/skills/dev-start/cepi_env.py` writes them to `<worktree>/.dev/env` (copying
the Google secrets from the main checkout's `.dev/secrets.env`), which is read as a fallback; real
environment variables always win.
"""

from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict

WORKTREE_ROOT = Path(__file__).resolve().parents[4]
DEV_ENV_FILE = WORKTREE_ROOT / ".dev" / "env"


def _emails(listed: str) -> frozenset[str]:
    return frozenset(e.strip().lower() for e in listed.split(",") if e.strip())


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=DEV_ENV_FILE, extra="ignore")

    cepi_env: str = "unknown"
    database_url: str
    # Separate database for pytest; tests never touch the environment's own data.
    test_database_url: str | None = None

    # The origin the browser uses (in development the Vite frontend, which proxies /api). Google's
    # redirect URI is built from it, so it must match one registered in the Google Cloud Console.
    cepi_public_url: str = "http://localhost:5200"

    # Google OAuth client ("Web application") from the Google Cloud Console.
    google_client_id: str = ""
    google_client_secret: str = ""
    # Comma-separated emails that may sign in without an invite link, case-insensitive.
    allowed_emails: str = ""
    # Comma-separated emails of who may publish recipes (`public`). Empty means nobody.
    recipe_publishers: str = ""
    # Whom to write to about one's data; the privacy page shows it to everyone.
    contact_email: str = ""
    # Signs the short-lived OAuth `state` cookie.
    session_secret: str = ""

    # The image model that generates recipe photos (`gemini`). Without a key there is none, and CEPI
    # doesn't offer it. Google retires image models within months, so the name is a setting.
    gemini_api_key: str = ""
    gemini_image_model: str = "gemini-nano-banana-3"
    # How many photos one person can generate in a calendar month; each costs about $0.034.
    photos_per_month: int = 30

    @property
    def allowed_email_set(self) -> frozenset[str]:
        return _emails(self.allowed_emails)

    def may_publish(self, email: str) -> bool:
        return email.lower() in _emails(self.recipe_publishers)

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret and self.session_secret)

    @property
    def public_origin(self) -> str:
        return self.cepi_public_url.rstrip("/")

    @property
    def cookies_secure(self) -> bool:
        """`Secure` cookies everywhere but plain-http development on localhost."""
        return urlsplit(self.cepi_public_url).scheme == "https"


@lru_cache
def get_settings() -> Settings:
    return Settings()
