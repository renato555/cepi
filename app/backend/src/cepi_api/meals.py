"""The meals of a day: what a recipe suits (`saving`) and what a planned meal is (`plan`)."""

from collections.abc import Iterable
from typing import Annotated, Literal, get_args

from pydantic import AfterValidator

MealName = Literal["breakfast", "lunch", "dinner", "snack"]
# In the order of a day.
MEALS: tuple[MealName, ...] = get_args(MealName)


def _in_order(meals: Iterable[MealName]) -> list[MealName]:
    return [meal for meal in MEALS if meal in meals]


# Each once, in the order of a day.
SuitedMeals = Annotated[list[MealName], AfterValidator(_in_order)]
