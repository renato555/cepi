"""An ingredient line: the text the cook reads plus fields for machines, and the check for new ones.

See docs/plans/structured-ingredients.md, Solution → An ingredient line.
"""

from typing import Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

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


def _is_none(value: object) -> bool:
    return value is None


class IngredientLine(BaseModel):
    """One ingredient line. Fields the line doesn't have are left out.

    Only `text` is certain: lines from before the structured fields have nothing else.
    """

    text: str = Field(
        description="The line as the cook reads it. Use metric weights for solids (grams) and "
        "millilitres for liquids where practical; for small amounts, common spoon/cup measures "
        "are fine.",
        examples=["200g unsalted butter", "2 cloves garlic, minced", "Salt and pepper to taste"],
    )
    quantity: str | None = Field(
        default=None,
        exclude_if=_is_none,
        description="The part of `text` that holds the amount, exactly as written. Scaling "
        "multiplies the numbers in it and leaves the rest of the line alone. Present exactly when "
        "`amount` is.",
        examples=["200–250g", "½", "1 can"],
    )
    item: str | None = Field(
        default=None,
        exclude_if=_is_none,
        description="What you buy, as a lowercase English name without amount, size, brand or "
        "preparation. Use the same name for the same thing in every recipe: amounts add up by it. "
        "When the line offers alternatives, the first one.",
        examples=["cucumber", "canned tuna", "chicken breast"],
    )
    amount: float | None = Field(
        default=None,
        exclude_if=_is_none,
        description="How much, in `unit`; the lower number of a range. Leave out when the line "
        "has no amount ('Salt and pepper to taste').",
        examples=[200, 0.5],
    )
    amount_max: float | None = Field(
        default=None,
        exclude_if=_is_none,
        description="The upper number of a range ('200–250g'); only for ranges.",
        examples=[250],
    )
    unit: Unit | None = Field(
        default=None,
        exclude_if=_is_none,
        description="The unit of `amount`, present exactly when `amount` is. Convert kg to g, and "
        "l and dl to ml; spoons stay spoons. Things you count are 'piece' ('1 large cucumber').",
    )
    optional: bool = Field(
        default=False,
        description="True for lines marked optional and for every line of an optional group.",
    )


class NewIngredientLine(IngredientLine):
    """A line about to be saved: validating one is the check every new line must pass.

    Stricter than `IngredientLine`, which must also show lines that were saved with only `text`.
    """

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    item: str = Field(
        description=IngredientLine.model_fields["item"].description,
        examples=IngredientLine.model_fields["item"].examples,
    )

    @model_validator(mode="after")
    def _check(self) -> Self:
        problems = []
        if not self.text.strip():
            problems.append("text is empty")
        if not self.item.strip():
            problems.append("item is empty")
        elif self.item != self.item.strip().lower():
            problems.append("item must be lowercase, without spaces around it")

        together = (self.quantity, self.amount, self.unit)
        if any(v is None for v in together) and any(v is not None for v in together):
            problems.append("quantity, amount and unit must be given together or not at all")
        if self.quantity is not None:
            if not self.quantity.strip():
                problems.append("quantity is empty")
            elif self.quantity not in self.text:
                problems.append("quantity must occur in text exactly as written")
        if self.amount is not None and self.amount <= 0:
            problems.append("amount must be more than 0")
        if self.amount_max is not None:
            if self.amount is None:
                problems.append("amount_max needs an amount")
            elif self.amount_max < self.amount:
                problems.append("amount_max must not be less than amount")

        if problems:
            raise ValueError("; ".join(problems))
        return self


class IngredientGroup(BaseModel):
    """A named group of lines, for recipes with distinct components."""

    group: str = Field(
        description="Group heading.", examples=["For the sauce", "For the dough", "To serve"]
    )
    items: list[IngredientLine]
