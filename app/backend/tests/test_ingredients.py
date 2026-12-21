"""The check a new ingredient line must pass (`NewIngredientLine`)."""

import pytest
from pydantic import ValidationError

from cepi_api.ingredients import UNITS, NewIngredientLine

RANGE = {
    "item": "water",
    "amount": 2,
    "amount_max": 3,
    "unit": "tbsp",
    "note": "warm, to loosen the sauce",
}


@pytest.mark.parametrize(
    "line",
    [
        RANGE,
        {**RANGE, "amount_max": 2},
        {"item": "lemon", "amount": 0.5, "unit": "piece"},
        {"item": "salt", "note": "to taste"},
        {"item": "basil", "optional": True},
    ],
)
def test_valid_lines_pass(line: dict) -> None:
    checked = NewIngredientLine.model_validate(line)
    assert checked.model_dump(exclude_none=True) == {"optional": False, **line}


def test_a_line_is_tidied_to_what_is_stored() -> None:
    line = NewIngredientLine(item=" water ", amount=1 / 3, amount_max=2 / 3, unit="cup", note="  ")
    assert line.model_dump() == {
        "item": "water",
        "amount": 0.333,
        "amount_max": 0.667,
        "unit": "cup",
        "note": None,
        "optional": False,
    }


@pytest.mark.parametrize("unit", UNITS)
def test_every_unit_passes(unit: str) -> None:
    assert NewIngredientLine.model_validate({**RANGE, "unit": unit}).unit == unit


def without(*fields: str) -> dict:
    return {key: value for key, value in RANGE.items() if key not in fields}


@pytest.mark.parametrize(
    ("line", "field", "problem"),
    [
        (without("item"), "item", "missing"),
        ({**RANGE, "item": " "}, "item", "string_too_short"),
        ({**RANGE, "item": "Water"}, "item", "item_not_lowercase"),
        ({**RANGE, "item": "w" * 101}, "item", "string_too_long"),
        ({**RANGE, "item": "wa\x00ter"}, "item", "invalid_character"),
        ({**RANGE, "note": "w" * 301}, "note", "string_too_long"),
        ({**RANGE, "unit": "ounce"}, "unit", "literal_error"),
        ({**RANGE, "amount_max": 1}, "amount_max", "range_reversed"),
        ({**RANGE, "amount": 0}, "amount", "amount_not_positive"),
        ({**RANGE, "amount": 0.0001}, "amount", "amount_not_positive"),
        ({**RANGE, "amount": 1e9}, "amount", "less_than_equal"),
        ({**RANGE, "amount": float("nan")}, "amount", "finite_number"),
        ({**RANGE, "amount": "2"}, "amount", "float_type"),
        (without("amount", "amount_max"), "amount", "amount_missing"),
        (without("amount", "unit"), "amount", "amount_missing"),
        (without("unit"), "unit", "unit_missing"),
        ({**RANGE, "size": "large"}, "size", "extra_forbidden"),
    ],
)
def test_each_broken_rule_names_its_field(line: dict, field: str, problem: str) -> None:
    with pytest.raises(ValidationError) as error:
        NewIngredientLine.model_validate(line)
    assert [(e["loc"], e["type"]) for e in error.value.errors()] == [((field,), problem)]


def test_all_problems_of_a_line_are_reported_together() -> None:
    with pytest.raises(ValidationError) as error:
        NewIngredientLine.model_validate({"item": "Water", "amount": -1})
    assert [e["loc"] for e in error.value.errors()] == [("item",), ("amount",), ("unit",)]
