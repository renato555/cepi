"""An ingredient line: the fields it is made of, and the check every new one must pass.

The app writes the line the cook reads from these fields. See docs/plans/recipe-editor.md,
Solution → An ingredient line.
"""

from typing import Annotated, Any, Literal, Self, get_args

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    StringConstraints,
    Tag,
    ValidationError,
    model_validator,
)
from pydantic_core import InitErrorDetails, PydanticCustomError

Unit = Literal[
    "g",
    "ml",
    "tsp",
    "tbsp",
    "cup",
    "piece",
    "clove",
    "can",
    "sheet",
    "handful",
    "pinch",
    "bunch",
]
UNITS: tuple[str, ...] = get_args(Unit)

MAX_LINES = 200


def _is_none(value: object) -> bool:
    return value is None


class IngredientLine(BaseModel):
    """One ingredient line. Fields the line doesn't have are left out."""

    item: str = Field(
        description="What you buy, as a lowercase singular name in the recipe's language, without "
        "amount, size, brand or preparation; in Croatian in the nominative, however the sentence "
        "would inflect it. Use the same name for the same thing in every recipe: amounts add up by "
        "it. When the line offers alternatives, the first one.",
        examples=["cucumber", "canned tuna", "chicken breast", "crveni luk", "brašno", "jaje"],
    )
    amount: float | None = Field(
        default=None,
        exclude_if=_is_none,
        description="How much, in `unit`; the lower number of a range. Leave out when the line "
        "has no amount ('Salt and pepper, to taste').",
        examples=[200, 0.5],
    )
    amount_max: float | None = Field(
        default=None,
        exclude_if=_is_none,
        description="The upper number of a range ('200–250 g'); only for ranges.",
        examples=[250],
    )
    unit: Unit | None = Field(
        default=None,
        exclude_if=_is_none,
        description="The unit of `amount`, present exactly when `amount` is. Use metric weights "
        "for solids (g) and millilitres for liquids (ml) where practical, spoons and cups for "
        "small amounts. Convert kg to g, and l and dl to ml; spoons stay spoons. Things you count "
        "are 'piece' ('1 large cucumber').",
    )
    note: str | None = Field(
        default=None,
        exclude_if=_is_none,
        description="Everything else the cook needs: size, preparation, alternatives, pack "
        "weight. In the recipe's language, written at the end of the line, and never scaled.",
        examples=["large, diced", "or spaghetti", "(160 g)", "to taste", "sitno nasjeckan"],
    )
    optional: bool = Field(
        default=False,
        description="True for optional lines and for every line of an optional group. The app "
        "adds '(optional)' to the line, in the recipe's language.",
    )


class IngredientGroup(BaseModel):
    """A named group of lines, for recipes with distinct components."""

    group: str = Field(
        description="Group heading, in the recipe's language.",
        examples=["For the sauce", "For the dough", "To serve", "Za umak"],
    )
    items: list[IngredientLine]


# --- the check ----------------------------------------------------------------------------------


def _storable(value: str) -> str:
    if "\x00" in value:  # PostgreSQL can't store it
        raise PydanticCustomError("invalid_character", "Contains a character that can't be saved")
    return value


Storable = AfterValidator(_storable)
# Text about to be saved. The limits come before `Storable`, so they are reported as string lengths.
Name = Annotated[str, StringConstraints(min_length=1, max_length=100), Storable]
Note = Annotated[str, StringConstraints(max_length=300), Storable]
WRITE_CONFIG = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)


def _like(model: type[BaseModel], field: str, default: Any = ..., **limits: Any) -> Any:
    """The same field in the model for writing: its guidance, plus limits."""
    read = model.model_fields[field]
    return Field(default, description=read.description, examples=read.examples, **limits)


class NewIngredientLine(BaseModel):
    """A line about to be saved: validating one is the check every new line must pass."""

    model_config = WRITE_CONFIG

    item: Name = _like(IngredientLine, "item")
    amount: float | None = _like(IngredientLine, "amount", None, strict=True, le=1_000_000)
    amount_max: float | None = _like(IngredientLine, "amount_max", None, strict=True, le=1_000_000)
    unit: Unit | None = _like(IngredientLine, "unit", None)
    note: Note | None = _like(IngredientLine, "note", None)
    optional: bool = _like(IngredientLine, "optional", False)

    @model_validator(mode="after")
    def _check(self) -> Self:
        problems: list[InitErrorDetails] = []

        def problem(field: str, code: str, message: str) -> None:
            error = PydanticCustomError(code, message)  # type: ignore[arg-type]
            problems.append(InitErrorDetails(type=error, loc=(field,), input=getattr(self, field)))

        if self.item != self.item.lower():
            problem("item", "item_not_lowercase", "The item must be lowercase")
        # As the database keeps them, so that what is returned is what is stored.
        for field in ("amount", "amount_max"):
            if (value := getattr(self, field)) is not None:
                setattr(self, field, round(value, 3))
        if not self.note:
            self.note = None

        if self.amount is None and self.unit is not None:
            problem("amount", "amount_missing", "A unit needs an amount")
        if self.amount is None and self.amount_max is not None:
            problem("amount", "amount_missing", "amount_max needs an amount")
        if self.amount is not None:
            if self.amount <= 0:
                problem("amount", "amount_not_positive", "The amount must be more than 0")
            if self.unit is None:
                problem(
                    "unit", "unit_missing", "An amount needs a unit; things you count are 'piece'"
                )
            if self.amount_max is not None and self.amount_max < self.amount:
                problem(
                    "amount_max",
                    "range_reversed",
                    "The upper number of a range must not be less than the lower one",
                )

        if problems:
            raise ValidationError.from_exception_data(type(self).__name__, problems)
        return self


class NewIngredientGroup(BaseModel):
    """A named group about to be saved."""

    model_config = WRITE_CONFIG

    group: Name = _like(IngredientGroup, "group")
    items: list[NewIngredientLine] = Field(min_length=1, max_length=MAX_LINES)


def _entry_kind(entry: Any) -> str:
    has_group = "group" in entry if isinstance(entry, dict) else hasattr(entry, "group")
    return "group" if has_group else "line"


# Told apart by `group`, so a problem is reported once, for what the entry is meant to be.
NewIngredientEntry = Annotated[
    Annotated[NewIngredientLine, Tag("line")] | Annotated[NewIngredientGroup, Tag("group")],
    Discriminator(_entry_kind),
]
