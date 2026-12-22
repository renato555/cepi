"""The four nutrition values, as recipes, the log and the targets share them.

They are always estimates, made by Claude or typed in; CEPI itself never makes one. See
docs/plans/nutrition.md.
"""

from collections.abc import Callable, Mapping
from typing import Annotated, Any, Literal, Self, get_args

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

from cepi_api.ingredients import WRITE_CONFIG

Nutrient = Literal["calories", "protein", "carbs", "fat"]
NUTRIENTS: tuple[Nutrient, ...] = get_args(Nutrient)

MAX_PER_SERVING = 5_000
MAX_EATEN = 100_000

CALORIES = "Energy in kcal."
PROTEIN = "Protein in grams."
CARBS = "Carbohydrates in grams, sugar and starch together, without fibre."
FAT = "Fat in grams."


def rounded(value: float) -> float:
    """As the database keeps them, so that what is returned is what is stored."""
    return round(value, 1)


_Rounded = AfterValidator(rounded)
PerServing = Annotated[float, Field(strict=True, ge=0, le=MAX_PER_SERVING), _Rounded]
Eaten = Annotated[float, Field(strict=True, ge=0, le=MAX_EATEN), _Rounded]


class Nutrition(BaseModel):
    """What one serving of a recipe contains: all four values, estimated."""

    model_config = WRITE_CONFIG

    calories: PerServing = Field(description=CALORIES)
    protein: PerServing = Field(description=PROTEIN)
    carbs: PerServing = Field(description=CARBS)
    fat: PerServing = Field(description=FAT)


class SomeNutrition(BaseModel):
    """Four values of which some may be unknown or not set; those are null."""

    model_config = ConfigDict(from_attributes=True)

    calories: float | None = Field(default=None, description=CALORIES)
    protein: float | None = Field(default=None, description=PROTEIN)
    carbs: float | None = Field(default=None, description=CARBS)
    fat: float | None = Field(default=None, description=FAT)


class EatenNutrition(BaseModel):
    """What was eaten, all of it together. Leave out what isn't known; at least one is needed."""

    model_config = WRITE_CONFIG

    calories: Eaten | None = Field(default=None, description=CALORIES)
    protein: Eaten | None = Field(default=None, description=PROTEIN)
    carbs: Eaten | None = Field(default=None, description=CARBS)
    fat: Eaten | None = Field(default=None, description=FAT)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if all(getattr(self, nutrient) is None for nutrient in NUTRIENTS):
            raise PydanticCustomError("nothing_known", "At least one of the four values is needed")
        return self


def values_of(source: object) -> dict[Nutrient, float | None]:
    """The four values of a recipe, a log entry, targets, or one of the models above."""
    return {nutrient: getattr(source, nutrient) for nutrient in NUTRIENTS}


def write_values(target: object, values: Mapping[Nutrient, float | None]) -> None:
    for nutrient in NUTRIENTS:
        setattr(target, nutrient, values[nutrient])


def each(source: object, change: Callable[[float], float]) -> dict[Nutrient, Any]:
    """The values with `change` made to those that are known."""
    return {
        nutrient: None if value is None else rounded(change(value))
        for nutrient, value in values_of(source).items()
    }
