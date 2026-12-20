"""Turn ingredient-parser-nlp output into Items (needs the nlp extra).

Only the first name in a line is used ("butter or oil" counts butter);
Item.text keeps the whole line.
"""
import re

from ingredient_parser import parse_ingredient
from ingredient_parser.dataclasses import CompositeIngredientAmount

from recipe_nutrition.calculate import Item
from recipe_nutrition.units import CONTAINER_UNITS, is_mass, is_volume, normalize_unit


def parse_line(text):
    """Parse one ingredient line into an Item, or None if it names nothing."""
    parsed = parse_ingredient(text, foundation_foods=True)
    return from_parsed(parsed, text)


def from_parsed(parsed, text):
    """Make an Item from a ParsedIngredient (parsed with foundation_foods=True)."""
    if not parsed.name:
        return None
    item = Item(name=parsed.name[0].text, text=text)

    for food in parsed.foundation_foods:
        if food.name_index == 0:
            item.fdc_id = food.fdc_id
            break

    if parsed.amount:
        main = parsed.amount[0]
        item.quantity, item.unit, item.quantity_max = amount_parts(main)
        size = find_size(parsed.amount)
        if size is not None:
            item.per_item_quantity, item.per_item_unit, _ = amount_parts(size)
        else:
            stated = stated_weight(parsed.amount)
            if stated is not None:
                item.quantity, item.unit, item.quantity_max = amount_parts(stated)
    # "2 large eggs": the parser files "large" as a size, not a unit.
    size = getattr(parsed, "size", None)
    if item.unit is None and size is not None:
        item.unit = size.text
    if is_inch_size(item.unit):
        # "1 9-inch pie crust": the inches are the crust's size, not an amount.
        item.unit = None
    return item


def is_inch_size(unit):
    """True for a size in inches the parser gave as the unit ("9 inch", "(9 inch)")."""
    if unit is None:
        return False
    return re.search(r"\binch", unit.lower()) is not None


def stated_weight(amounts):
    """The weight a line gives besides a cup or count, or None.

    "2/3 cup (150 g) starter", "1 1/2 tsp (15 g) salt": the line's own
    weight is better than any cup-to-grams conversion.
    """
    first_unit = normalize_unit(unit_text(getattr(amounts[0], "unit", None)))
    if is_mass(first_unit):
        return None
    for amount in amounts[1:]:
        unit = normalize_unit(unit_text(getattr(amount, "unit", None)))
        if is_mass(unit) and not isinstance(amount, CompositeIngredientAmount):
            return amount
    return None


def find_size(amounts):
    """The size of each item, or None.

    "1 (14.5 oz) can", "1 can (15 oz)", "2 cans (4 oz each)": when the first
    amount is a container, the next weight or volume is the size of each.
    So it is after a plain count: "1 8 oz cream cheese", "4 6-ounce salmon
    fillets". Otherwise only an amount the parser marks as singular counts,
    so the "(100 g)" in "1 cup (100 g)" stays a second way of saying the same.
    """
    first_unit = normalize_unit(unit_text(getattr(amounts[0], "unit", None)))
    for amount in amounts[1:]:
        unit = normalize_unit(unit_text(getattr(amount, "unit", None)))
        if not is_mass(unit) and not is_volume(unit):
            continue
        if first_unit is None or first_unit in CONTAINER_UNITS or getattr(amount, "SINGULAR", False):
            return amount
    return None


def amount_parts(amount):
    """Return (quantity, unit, quantity_max) as plain floats and text."""
    if isinstance(amount, CompositeIngredientAmount):
        # "1 lb 2 oz": add the parts up in the first part's unit.
        combined = amount.combined()
        return float(combined.magnitude), unit_text(combined.units), None
    quantity = to_number(amount.quantity)
    quantity_max = to_number(amount.quantity_max)
    return quantity, unit_text(amount.unit), quantity_max


def to_number(value):
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def unit_text(unit):
    if unit is None:
        return None
    text = str(unit).strip()
    if text == "":
        return None
    return text
