"""Turn ingredient-parser-nlp output into Items (needs the nlp extra).

Only the first name in a line is used ("butter or oil" counts butter);
Item.text keeps the whole line.
"""
from ingredient_parser import parse_ingredient
from ingredient_parser.dataclasses import CompositeIngredientAmount

from recipe_nutrition.calculate import Item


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

    main = None
    per_item = None
    for amount in parsed.amount:
        if getattr(amount, "SINGULAR", False):
            if per_item is None:
                per_item = amount
        elif main is None:
            main = amount
    if main is None:
        main = per_item
        per_item = None

    if main is not None:
        item.quantity, item.unit, item.quantity_max = amount_parts(main)
    if per_item is not None:
        item.per_item_quantity, item.per_item_unit, _ = amount_parts(per_item)
    # "2 large eggs": the parser files "large" as a size, not a unit.
    size = getattr(parsed, "size", None)
    if item.unit is None and size is not None:
        item.unit = size.text
    return item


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
    text = str(unit).strip()
    if text == "":
        return None
    return text
