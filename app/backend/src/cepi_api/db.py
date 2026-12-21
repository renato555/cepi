from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from cepi_api.config import get_settings


class Base(DeclarativeBase):
    """Base class for all ORM models. Alembic autogenerates migrations from its metadata."""


@lru_cache
def get_engine() -> Engine:
    # Errors end up in the log, and what people write (recipes, preferences) must not.
    return create_engine(get_settings().database_url, pool_pre_ping=True, hide_parameters=True)


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def new_session() -> Session:
    """For code outside the API's routes: `with new_session() as db:`."""
    return _session_factory()()


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request."""
    with new_session() as session:
        yield session
