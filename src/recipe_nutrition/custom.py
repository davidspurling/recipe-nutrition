"""Custom foods: foods typed in from a nutrition label, for ingredients
USDA lacks or matches badly (a brand, a mix).

A label gives values per serving: a serving size in grams and the
household serving it is ("2 tbsp", "1 packet", "3 cookies"). A custom
food keeps them per 100 g, like the USDA foods, so lines naming it count
the same way: by weight, and by the label's serving. A volume serving
("2 tbsp") lets other volumes convert ("1 cup"); a serving of items
("1 packet", "3 cookies") gives the grams in one item.
"""
import math
import re
from dataclasses import dataclass, field
from fractions import Fraction

from recipe_nutrition.foods import Portion
from recipe_nutrition.units import is_mass, is_volume, normalize_unit

# Label value -> nutrient key in calculate's results.
LABEL_KEYS = {
    "calories": "energy_kcal",
    "fat_g": "fat_g",
    "saturated_fat_g": "saturated_fat_g",
    "carbs_g": "carbs_g",
    "fiber_g": "fiber_g",
    "sugars_g": "sugars_g",
    "protein_g": "protein_g",
    "sodium_mg": "sodium_mg",
    "cholesterol_mg": "cholesterol_mg",
}
# "1", "1.5", "1/4", "1 1/2" at the start of a serving.
SERVING_NUMBER = re.compile(r"^(\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?|\.\d+)\s*(.*)$")


class CustomFoodError(Exception):
    """A custom food's values are not valid; the message says which."""


@dataclass
class CustomFood:
    """A food from a nutrition label, stored per 100 g.

    name: the food's name, shown on result lines.
    serving: the label's household serving ("2 tbsp"), or None.
    unit: the serving's standard unit name ("tablespoon", "packet"), or None.
    unit_grams: grams in one of that unit.
    per_100g: {nutrient key: amount per 100 g}; a key the label didn't
        give is absent.
    """
    name: str
    serving: str | None = None
    unit: str | None = None
    unit_grams: float | None = None
    per_100g: dict = field(default_factory=dict)

    def portions(self):
        """The serving as a Portion when it is a volume, so volumes convert."""
        if self.unit is not None and is_volume(self.unit):
            return [Portion(words=[self.unit], grams=self.unit_grams, text=self.serving)]
        return []

    def grams(self):
        """{unit: grams in one} when the serving is a number of items.

        "1 packet" counts "2 packets" and also a plain "2" of the food.
        """
        if self.unit is None or is_volume(self.unit) or is_mass(self.unit):
            return {}
        return {self.unit: self.unit_grams, "count": self.unit_grams}


def from_label(name, serving_grams, serving=None, **values):
    """Make a CustomFood from label values per serving.

    serving_grams: the serving size in grams, more than 0.
    serving: the household serving ("2 tbsp", "1 packet"), optional.
    values: label values per serving, by the names in LABEL_KEYS
        (calories, fat_g, ...). calories is required; leave out a value
        the label doesn't give. Each must be a number, 0 or more.
    """
    name = (name or "").strip()
    if not name:
        raise CustomFoodError("the food's name is empty")
    if not is_number(serving_grams) or serving_grams <= 0:
        raise CustomFoodError(f"{name}: the serving size must be a number of grams more than 0")
    unknown = set(values) - set(LABEL_KEYS)
    if unknown:
        raise CustomFoodError(f"{name}: unknown label values {sorted(unknown)}")
    if values.get("calories") is None:
        raise CustomFoodError(f"{name}: calories are required")

    per_100g = {}
    for label_key, value in values.items():
        if value is None:
            continue
        if not is_number(value) or value < 0:
            raise CustomFoodError(f"{name}: {label_key} must be a number, 0 or more")
        per_100g[LABEL_KEYS[label_key]] = value * 100 / serving_grams

    unit = None
    unit_grams = None
    if serving is not None and serving.strip():
        serving = serving.strip()
        count, unit = parse_serving(name, serving)
        unit_grams = serving_grams / count
    else:
        serving = None
    return CustomFood(name=name, serving=serving, unit=unit, unit_grams=unit_grams, per_100g=per_100g)


def parse_serving(name, serving):
    """(how many, standard unit) for "2 tbsp", "1/4 cup", "1 packet", "packet".

    Anything in brackets is dropped: "2 tbsp (30 g)" is 2 tbsp.
    """
    text = re.sub(r"\(.*?\)", " ", serving).strip()
    count = 1.0
    match = SERVING_NUMBER.match(text)
    if match is not None:
        count = 0.0
        for part in match.group(1).split():
            count += float(Fraction(part))
        text = match.group(2).strip()
    if count <= 0:
        raise CustomFoodError(f"{name}: the serving '{serving}' must be more than 0")
    if not text:
        raise CustomFoodError(f"{name}: the serving '{serving}' needs a unit, like '2 tbsp' or '1 packet'")
    unit = normalize_unit(text)
    if not is_mass(unit) and not is_volume(unit):
        # "3 cookies (30 g)", "1 large egg": the first word is the item.
        unit = normalize_unit(text.split()[0])
    return count, unit


def is_number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(value)
