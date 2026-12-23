"""The four nutrition values, that a recipe can have per serving.

They are always estimates, made by Claude or typed in; CEPI itself never makes one. See
docs/plans/nutrition.md.
"""

from collections.abc import Mapping
from typing import Annotated, Literal, get_args

from pydantic import AfterValidator, BaseModel, Field

from cepi_api.ingredients import WRITE_CONFIG

Nutrient = Literal["calories", "protein", "carbs", "fat"]
NUTRIENTS: tuple[Nutrient, ...] = get_args(Nutrient)

MAX_PER_SERVING = 5_000

CALORIES = "Energy in kcal."
PROTEIN = "Protein in grams."
CARBS = "Carbohydrates in grams, sugar and starch together, without fibre."
FAT = "Fat in grams."


def rounded(value: float) -> float:
    """As the database keeps them, so that what is returned is what is stored."""
    return round(value, 1)


_Rounded = AfterValidator(rounded)
PerServing = Annotated[float, Field(strict=True, ge=0, le=MAX_PER_SERVING), _Rounded]


class Nutrition(BaseModel):
    """What one serving of a recipe contains: all four values, estimated."""

    model_config = WRITE_CONFIG

    calories: PerServing = Field(description=CALORIES)
    protein: PerServing = Field(description=PROTEIN)
    carbs: PerServing = Field(description=CARBS)
    fat: PerServing = Field(description=FAT)


def values_of(source: object) -> dict[Nutrient, float | None]:
    """The four values of a recipe or of the model above."""
    return {nutrient: getattr(source, nutrient) for nutrient in NUTRIENTS}


def write_values(target: object, values: Mapping[Nutrient, float | None]) -> None:
    for nutrient in NUTRIENTS:
        setattr(target, nutrient, values[nutrient])
