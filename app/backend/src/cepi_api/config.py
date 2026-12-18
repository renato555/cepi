"""Settings, read from environment variables.

In development, `scripts/cepi_env.py` writes them to `<worktree>/.dev/env`, which is read as a
fallback; real environment variables always win.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

WORKTREE_ROOT = Path(__file__).resolve().parents[4]
DEV_ENV_FILE = WORKTREE_ROOT / ".dev" / "env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=DEV_ENV_FILE, extra="ignore")

    cepi_env: str = "unknown"
    database_url: str
    # Separate database for pytest; tests never touch the environment's own data.
    test_database_url: str | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
