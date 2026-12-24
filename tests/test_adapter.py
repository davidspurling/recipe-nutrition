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


@pytest.mark.parametrize("line, quantity, size", [
    ("1 can (15 oz) dark red kidney beans, drained", 1.0, 15.0),
    ("2 cans (4oz each) mushroom stems and pieces", 2.0, 4.0),
    ("1 can 8 oz mushrooms", 1.0, 8.0),
])
def test_size_after_a_container(line, quantity, size):
    item = parse_line(line)
    assert (item.quantity, item.unit, item.per_item_quantity, item.per_item_unit) == (quantity, "can", size, "ounce")


def test_equivalent_amount_is_not_a_size():
    # The line's own weight is used instead of the cup (it is not a size of each).
    item = parse_line("1 cup (100 g) flour")
    assert (item.quantity, item.unit, item.per_item_quantity) == (100.0, "gram", None)


@pytest.mark.parametrize("line, quantity, unit", [
    ("2/3 cup (150 g) sour dough starter", 150.0, "gram"),
    ("1 1/2 tsp (15 g) fine sea salt", 15.0, "gram"),
    ("8 oz (227 g) cream cheese", 8.0, "ounce"),     # already a weight: kept
])
def test_stated_weight_wins(line, quantity, unit):
    item = parse_line(line)
    assert (item.quantity, item.unit) == (quantity, unit)


@pytest.mark.parametrize("line", [
    "1 9-inch graham cracker crust",
    "1 (9-inch) frozen pie crust",
    "1 deep-dish 9-inch graham cracker crust",
])
def test_inches_are_a_size_not_a_unit(line):
    item = parse_line(line)
    assert (item.quantity, item.unit) == (1.0, None)


def test_pinch_is_not_an_inch():
    item = parse_line("1 pinch salt")
    assert item.unit == "pinch"


@pytest.mark.parametrize("line, quantity, size, unit", [
    ("1 8 oz cream cheese", 1.0, 8.0, "ounce"),
    ("4 6-ounce salmon fillets", 4.0, 6.0, "ounce"),
])
def test_size_after_a_plain_count(line, quantity, size, unit):
    item = parse_line(line)
    assert (item.quantity, item.per_item_quantity, item.per_item_unit) == (quantity, size, unit)


@pytest.mark.parametrize("line, quantity, unit", [
    ("3 large apples (about 2 pounds)", 2.0, "pound"),
    ("3 large apples, about 2 pounds, peeled", 2.0, "pound"),
    ("4 (about 1 1/4 lb) pork chops", 1.25, "pound"),
    ("2 onions (approximately 1 pound)", 1.0, "pound"),
    ("3 onions (about 2 cups)", 2.0, "cup"),
])
def test_about_after_a_count_is_the_total(line, quantity, unit):
    item = parse_line(line)
    assert (item.quantity, item.unit, item.per_item_quantity) == (quantity, unit, None)


def test_about_range_is_the_total():
    item = parse_line("4 chicken breasts (about 1 1/2 to 2 pounds)")
    assert (item.quantity, item.quantity_max, item.unit) == (1.5, 2.0, "pound")


@pytest.mark.parametrize("line, quantity, size", [
    ("4 (6-ounce) chicken breasts", 4.0, 6.0),
    ("4 (about 6-ounce) salmon fillets", 4.0, 6.0),
    ("2 large baking potatoes (about 8 ounces each)", 2.0, 8.0),
    ("2 sweet potatoes, about 8 ounces apiece", 2.0, 8.0),
    ("2 cans (about 15 oz) black beans", 2.0, 15.0),
])
def test_about_can_still_be_the_size_of_each(line, quantity, size):
    item = parse_line(line)
    assert (item.quantity, item.per_item_quantity, item.per_item_unit) == (quantity, size, "ounce")
