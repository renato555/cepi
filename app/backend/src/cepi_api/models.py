"""ORM models. Import every model here (or from a module imported here) so Alembic sees it."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from cepi_api.db import Base


class User(Base):
    """One row per person. Google is the only sign-in method, so its id lives here."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Google's stable user id (`sub`); the email can change, this never does.
    google_sub: Mapped[str] = mapped_column(String(255), unique=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    name: Mapped[str | None] = mapped_column(Text)
    picture_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class UserSession(Base):
    """One row per signed-in browser. The cookie holds a random token; `id` is its SHA-256."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="sessions")


class Recipe(Base):
    """One row per recipe, private to its owner. `recipes/recipe.schema.json` stays the exchange
    format (import, API, later the MCP); this stores it in queryable columns."""

    __tablename__ = "recipes"
    __table_args__ = (UniqueConstraint("owner_id", "slug"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # No index of its own: the (owner_id, slug) unique index serves "this owner's recipes".
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Lowercase hyphenated title, unique per owner; used in URLs.
    slug: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    # Text, so ranges like "2–4" stay as written.
    servings: Mapped[str] = mapped_column(Text)
    # Parsed from "1 hr 15 min"; shown back in that format (`recipe_import.format_minutes`).
    prep_minutes: Mapped[int] = mapped_column(Integer)
    cook_minutes: Mapped[int] = mapped_column(Integer)
    # Strings and {"group", "items"} objects, exactly as in the schema.
    ingredients: Mapped[list[Any]] = mapped_column(JSONB)
    instructions: Mapped[list[str]] = mapped_column(ARRAY(Text))
    # Empty when the recipe has none (the schema then omits the field).
    notes: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    image: Mapped["RecipeImage | None"] = relationship(
        back_populates="recipe", cascade="all, delete-orphan", passive_deletes=True
    )


class RecipeImage(Base):
    """The recipe's photo. A table of its own so listing recipes never loads image bytes."""

    __tablename__ = "recipe_images"

    recipe_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True
    )
    # image/jpeg, image/png or image/webp.
    content_type: Mapped[str] = mapped_column(String(50))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    # Also the image's version for caching (ETag).
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    recipe: Mapped[Recipe] = relationship(back_populates="image")


__all__ = ["Base", "Recipe", "RecipeImage", "User", "UserSession"]
