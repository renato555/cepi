"""ORM models. Import every model here (or from a module imported here) so Alembic sees it."""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.orderinglist import ordering_list
from sqlalchemy.orm import Mapped, mapped_column, relationship

from cepi_api.addresses import address
from cepi_api.db import Base


class Household(Base):
    """People who cook together (`households`). Everyone is in exactly one, alone at first; what a
    household owns together, its meal plan and its groceries, hangs on it. One that nobody is in any
    more is deleted."""

    __tablename__ = "households"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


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

    # Who lives together. Changes only in `households`, under its lock.
    household_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("households.id"), index=True)

    # What the person likes and doesn't eat, as markdown (`preferences`). Read only when asked for.
    preferences: Mapped[str] = mapped_column(Text, server_default="", deferred=True)
    # One more with every save.
    preferences_version: Mapped[int] = mapped_column(Integer, server_default="0", deferred=True)

    household: Mapped[Household] = relationship()
    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )


class HouseholdInvitation(Base):
    """An invitation for whoever signs in with this address, now or later. It gives no access until
    they accept it."""

    __tablename__ = "household_invitations"
    __table_args__ = (UniqueConstraint("household_id", "email"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"))
    # In lower case.
    email: Mapped[str] = mapped_column(String(320), index=True)
    # A member of the household: the invitation goes when they do.
    invited_by_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    invited_by: Mapped[User] = relationship()


class Grocery(Base):
    """Something the household has at home or has to buy (`groceries`)."""

    __tablename__ = "groceries"
    __table_args__ = (
        # A removed one doesn't count: the item can be added again before that one is gone.
        Index(
            "uq_groceries_household_id_name",
            "household_id",
            "name",
            unique=True,
            postgresql_where=text("removed_at IS NULL"),
        ),
        CheckConstraint(
            "CASE WHEN to_buy THEN bought IS NULL ELSE amounts = '{}' END",
            name="ck_groceries_amounts",
        ),
        CheckConstraint("(bought IS NULL) = (bought_at IS NULL)", name="ck_groceries_bought"),
    )

    # A tick names it, so that one sent late finds nothing when the item went and came back.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"))
    # Written like `RecipeIngredient.item`, always in lower case.
    name: Mapped[str] = mapped_column(Text)
    # Otherwise it is at home.
    to_buy: Mapped[bool] = mapped_column(Boolean)
    # How much to buy, by unit; empty when nobody said, and for what is at home.
    amounts: Mapped[dict[str, float]] = mapped_column(JSONB)
    # Empty when there is none.
    note: Mapped[str] = mapped_column(Text)
    # One of `sections.Section`; empty when nobody moved it.
    section: Mapped[str | None] = mapped_column(String(30))
    # One more whenever more is needed: a tick from before doesn't count then.
    version: Mapped[int] = mapped_column(Integer)
    # When someone last changed or confirmed it.
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Only for what is at home because it was bought: `amounts` as they were, to undo that.
    bought: Mapped[dict[str, float] | None] = mapped_column(JSONB(none_as_null=True))
    bought_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A removed item is nowhere any more; it is kept for a while to undo that.
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlannedMeal(Base):
    """A meal in the household's plan (`plan`): a recipe to cook, leftovers of one, or a text."""

    __tablename__ = "planned_meals"
    __table_args__ = (
        CheckConstraint(
            "CASE WHEN from_recipe THEN leftovers = (servings IS NULL)"
            " ELSE recipe_id IS NULL AND servings IS NULL AND NOT leftovers END",
            name="ck_planned_meals_kind",
        ),
        Index("ix_planned_meals_household_id_day", "household_id", "day"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    household_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("households.id", ondelete="CASCADE"))
    # The calendar date as the people see it; whoever plans the meal says it.
    day: Mapped[date] = mapped_column(Date)
    # One of `meals.MEALS`, or none.
    label: Mapped[str | None] = mapped_column(String(10))
    # The text, or the recipe's title when it was planned: what stays when the recipe goes.
    title: Mapped[str] = mapped_column(Text)
    from_recipe: Mapped[bool] = mapped_column(Boolean)
    # Empty once the recipe is deleted. Knowing it gives no access: `recipes.can_read` decides.
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recipes.id", ondelete="SET NULL"), index=True
    )
    # How many are cooked; only for a recipe that isn't leftovers.
    servings: Mapped[int | None] = mapped_column(Integer)
    leftovers: Mapped[bool] = mapped_column(Boolean)
    # What this recipe needs was added to the groceries (`grocery_needs`).
    in_groceries: Mapped[bool] = mapped_column(Boolean)
    # Orders the meals with the same label.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # A removed meal is in no plan any more; it is kept for a while to undo that.
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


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


class NutritionColumns:
    """The four values of `nutrition`: kcal, and grams."""

    calories: Mapped[float | None] = mapped_column(Numeric(8, 1, asdecimal=False))
    protein: Mapped[float | None] = mapped_column(Numeric(8, 1, asdecimal=False))
    carbs: Mapped[float | None] = mapped_column(Numeric(8, 1, asdecimal=False))
    fat: Mapped[float | None] = mapped_column(Numeric(8, 1, asdecimal=False))


class Recipe(NutritionColumns, Base):
    """One row per recipe. It belongs to one person; `recipes.can_read` says who else may read it.
    Recipes live only here, not in files."""

    __tablename__ = "recipes"
    # The nutrition of one serving: all four values, or none.
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(calories, protein, carbs, fat) IN (0, 4)", name="ck_recipes_nutrition"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    # Finds the recipe in its address (`addresses`); never changes. Knowing it gives no access.
    code: Mapped[str] = mapped_column(String(20), unique=True)
    title: Mapped[str] = mapped_column(Text)
    # Empty when the recipe has none.
    description: Mapped[str] = mapped_column(Text)
    # How many people the amounts feed as written.
    servings: Mapped[int] = mapped_column(Integer)
    # Shown as "1 hr 15 min" (`recipes.format_minutes`).
    prep_minutes: Mapped[int] = mapped_column(Integer)
    cook_minutes: Mapped[int] = mapped_column(Integer)
    instructions: Mapped[list[str]] = mapped_column(ARRAY(Text))
    # Empty when the recipe has none (the API then omits the field).
    notes: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    # The meals it suits, some of `meals.MEALS`; empty when nobody said.
    meals: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default=text("'{}'"))
    # The ingredient lines or the servings changed after the nutrition was last set or confirmed.
    nutrition_outdated: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # One more with every save of the content; the photo isn't part of it.
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # In the recipe's order; `position` follows from the place in the list.
    ingredients: Mapped[list["RecipeIngredient"]] = relationship(
        back_populates="recipe",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="RecipeIngredient.position",
        collection_class=ordering_list("position"),
    )
    image: Mapped["RecipeImage | None"] = relationship(
        back_populates="recipe", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def address(self) -> str:
        return address(self.title, self.code)


class RecipeIngredient(Base):
    """One ingredient line. `ingredients.IngredientLine` describes the fields.

    New lines must pass the check in `ingredients.NewIngredientLine`.
    """

    __tablename__ = "recipe_ingredients"

    recipe_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True
    )
    # From 0, across the whole recipe.
    position: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    # The heading the line stands under, e.g. "For the sauce"; neighbours with the same one form
    # the group.
    group_name: Mapped[str | None] = mapped_column(Text)
    item: Mapped[str] = mapped_column(Text)
    amount: Mapped[float | None] = mapped_column(Numeric(10, 3, asdecimal=False))
    amount_max: Mapped[float | None] = mapped_column(Numeric(10, 3, asdecimal=False))
    # One of `ingredients.UNITS`.
    unit: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text)
    optional: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())

    recipe: Mapped[Recipe] = relationship(back_populates="ingredients")


class RecipeImage(Base):
    """The recipe's photo. A table of its own so listing recipes never loads image bytes."""

    __tablename__ = "recipe_images"

    recipe_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True
    )
    # New photos are always image/jpeg (`photos.prepare_photo`).
    content_type: Mapped[str] = mapped_column(String(50))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    # Also the image's version for caching (ETag).
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    recipe: Mapped[Recipe] = relationship(back_populates="image")


class RecipeLink(Base):
    """The recipe's public link, while it is on: whoever has the token may read the recipe."""

    __tablename__ = "recipe_links"

    recipe_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("recipes.id", ondelete="CASCADE"), primary_key=True
    )
    # As it is in the link, not hashed: the owner can copy the link again.
    token: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PhotoGeneration(Base):
    """One try to generate a photo (`generation`): its state, and what counts for the quota."""

    __tablename__ = "photo_generations"
    __table_args__ = (Index("ix_photo_generations_user_id_started_at", "user_id", "started_at"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Who started it: it counts for their quota.
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Empty once the recipe is deleted; the row stays, because the picture still counts.
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recipes.id", ondelete="SET NULL"), index=True
    )
    # "running", "done" (the picture was delivered) or "failed".
    status: Mapped[str] = mapped_column(String(10))
    # Why it failed: a key of `generation.PROBLEMS`.
    problem: Mapped[str | None] = mapped_column(String(20))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# --- what people eat (`log`) ----------------------------------------------------------------------


class LogEntry(NutritionColumns, Base):
    """Something a person ate. Private to them. The values are the entry's own: they stay as they
    are when the recipe changes or goes."""

    __tablename__ = "log_entries"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(calories, protein, carbs, fat) > 0", name="ck_log_entries_nutrition"
        ),
        Index("ix_log_entries_user_id_day", "user_id", "day"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The calendar date as the person sees it; whoever writes the entry says it.
    day: Mapped[date] = mapped_column(Date)
    name: Mapped[str] = mapped_column(Text)
    # Only for an entry that came from a recipe: how many servings were eaten.
    servings: Mapped[float | None] = mapped_column(Numeric(6, 3, asdecimal=False))
    # Where it came from. Knowing it gives no access: `recipes.can_read` still decides.
    recipe_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("recipes.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NutritionTargets(NutritionColumns, Base):
    """What a person wants to eat a day; a value without a target is empty. Private to them."""

    __tablename__ = "nutrition_targets"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


# --- apps connected to CEPI (`oauth`) -------------------------------------------------------------


class OAuthClient(Base):
    """An app that registered itself, such as one installation of Claude Code. Proves nothing: any
    program can register under any name."""

    __tablename__ = "oauth_clients"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    # Where people may be sent back to after signing in.
    redirect_uris: Mapped[list[str]] = mapped_column(ARRAY(Text))
    # When it registered or was last allowed; long unused ones are removed.
    last_used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class OAuthCode(Base):
    """A one-time code: someone pressed Allow, and the app hasn't exchanged it for tokens yet."""

    __tablename__ = "oauth_codes"

    # The SHA-256 of the code.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    client_id: Mapped[str] = mapped_column(
        ForeignKey("oauth_clients.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    redirect_uri: Mapped[str] = mapped_column(Text)
    # Whether the app named the address itself; then it must name it again for the exchange.
    redirect_uri_given: Mapped[bool] = mapped_column(Boolean)
    code_challenge: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AppConnection(Base):
    """An app that may use the MCP as this person. Deleting the row ends its access at once."""

    __tablename__ = "app_connections"
    __table_args__ = (UniqueConstraint("user_id", "client_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[str] = mapped_column(
        ForeignKey("oauth_clients.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped[User] = relationship()
    client: Mapped[OAuthClient] = relationship()


class OAuthToken(Base):
    """An access or refresh token of a connection."""

    __tablename__ = "oauth_tokens"

    # The SHA-256 of the token.
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    connection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("app_connections.id", ondelete="CASCADE"), index=True
    )
    # "access" or "refresh".
    kind: Mapped[str] = mapped_column(String(10))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Refresh tokens only: when it was used and a new one took its place.
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    connection: Mapped[AppConnection] = relationship()


__all__ = [
    "AppConnection",
    "Base",
    "Grocery",
    "Household",
    "HouseholdInvitation",
    "LogEntry",
    "NutritionTargets",
    "OAuthClient",
    "OAuthCode",
    "OAuthToken",
    "PhotoGeneration",
    "PlannedMeal",
    "Recipe",
    "RecipeImage",
    "RecipeIngredient",
    "RecipeLink",
    "User",
    "UserSession",
]
