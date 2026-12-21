"""The check a new ingredient line must pass (`NewIngredientLine`)."""

import pytest
from pydantic import ValidationError

from cepi_api.ingredients import UNITS, NewIngredientLine

RANGE = {
    "text": "2–3 tbsp warm water (to loosen the sauce)",
    "quantity": "2–3 tbsp",
    "item": "water",
    "amount": 2,
    "amount_max": 3,
    "unit": "tbsp",
}


@pytest.mark.parametrize(
    "line",
    [
        RANGE,
        {**RANGE, "amount_max": 2},
        {"text": "½ lemon", "quantity": "½", "item": "lemon", "amount": 0.5, "unit": "piece"},
        {"text": "1kg flour", "quantity": "1kg", "item": "flour", "amount": 1000, "unit": "g"},
        {"text": "Salt to taste", "item": "salt"},
        {"text": "Basil (optional)", "item": "basil", "optional": True},
    ],
)
def test_valid_lines_pass(line: dict) -> None:
    checked = NewIngredientLine.model_validate(line)
    assert checked.model_dump() == {"optional": False, **line}


@pytest.mark.parametrize("unit", UNITS)
def test_every_unit_passes(unit: str) -> None:
    assert NewIngredientLine.model_validate({**RANGE, "unit": unit}).unit == unit


def without(*fields: str) -> dict:
    return {key: value for key, value in RANGE.items() if key not in fields}


@pytest.mark.parametrize(
    ("line", "problem"),
    [
        (without("text"), "text\n  Field required"),
        ({"text": " ", "item": "salt"}, "text is empty"),
        (without("item"), "item\n  Field required"),
        ({**RANGE, "item": " "}, "item is empty"),
        ({**RANGE, "item": "Water"}, "item must be lowercase"),
        ({**RANGE, "item": "water "}, "item must be lowercase"),
        ({**RANGE, "quantity": "2-3 tbsp"}, "quantity must occur in text"),
        ({**RANGE, "quantity": ""}, "quantity is empty"),
        ({**RANGE, "unit": "ounce"}, "unit\n  Input should be"),
        ({**RANGE, "amount_max": 1}, "amount_max must not be less than amount"),
        ({**RANGE, "amount": 0}, "amount must be more than 0"),
        ({**RANGE, "amount": float("nan")}, "amount\n  Input should be a finite number"),
        (without("quantity"), "must be given together"),
        (without("amount", "amount_max"), "must be given together"),
        (without("unit"), "must be given together"),
        ({"text": "Salt", "item": "salt", "unit": "pinch"}, "must be given together"),
        ({"text": "Salt", "item": "salt", "amount_max": 2}, "amount_max needs an amount"),
        ({**RANGE, "note": "warm"}, "note\n  Extra inputs are not permitted"),
    ],
)
def test_each_broken_rule_is_rejected(line: dict, problem: str) -> None:
    with pytest.raises(ValidationError) as error:
        NewIngredientLine.model_validate(line)
    assert problem in str(error.value)
