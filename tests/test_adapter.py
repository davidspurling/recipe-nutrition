import pytest

pytest.importorskip("ingredient_parser")

from recipe_nutrition.adapters.ingredient_parser_nlp import parse_line  # noqa: E402


def test_can_with_size():
    item = parse_line("1 (14.5 oz) can diced tomatoes")
    assert item.name == "diced tomatoes"
    assert item.quantity == 1.0
    assert item.unit == "can"
    assert item.per_item_quantity == 14.5
    assert item.per_item_unit == "ounce"
    assert item.fdc_id is not None


def test_size_word_becomes_unit():
    item = parse_line("2 large eggs")
    assert item.quantity == 2.0
    assert item.unit == "large"


def test_range():
    item = parse_line("1-2 tbsp olive oil")
    assert (item.quantity, item.quantity_max, item.unit) == (1.0, 2.0, "tablespoon")


def test_no_amount():
    item = parse_line("salt to taste")
    assert item.name == "salt"
    assert item.quantity is None
