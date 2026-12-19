"""Unit names: aliases, mass and volume sizes."""

# Grams in one unit.
MASS_GRAMS = {
    "milligram": 0.001,
    "gram": 1.0,
    "kilogram": 1000.0,
    "ounce": 28.349523125,
    "pound": 453.59237,
}

# Teaspoons in one unit (US measures).
VOLUME_TSP = {
    "pinch": 1 / 16,
    "dash": 1 / 8,
    "teaspoon": 1.0,
    "tablespoon": 3.0,
    "fluid ounce": 6.0,
    "cup": 48.0,
    "pint": 96.0,
    "quart": 192.0,
    "gallon": 768.0,
    "milliliter": 0.202884,
    "liter": 202.884,
}

ALIASES = {
    "mg": "milligram",
    "g": "gram",
    "gm": "gram",
    "gr": "gram",
    "grams": "gram",
    "kg": "kilogram",
    "oz": "ounce",
    "ounces": "ounce",
    "lb": "pound",
    "lbs": "pound",
    "pounds": "pound",
    "tsp": "teaspoon",
    "tsps": "teaspoon",
    "teaspoons": "teaspoon",
    "tbsp": "tablespoon",
    "tbsps": "tablespoon",
    "tbs": "tablespoon",
    "tbl": "tablespoon",
    "tablespoons": "tablespoon",
    "fl oz": "fluid ounce",
    "fluid_ounce": "fluid ounce",
    "fluid ounces": "fluid ounce",
    "c": "cup",
    "cups": "cup",
    "pt": "pint",
    "pints": "pint",
    "qt": "quart",
    "quarts": "quart",
    "gal": "gallon",
    "gallons": "gallon",
    "ml": "milliliter",
    "milliliters": "milliliter",
    "millilitre": "milliliter",
    "l": "liter",
    "liters": "liter",
    "litre": "liter",
}

# Words that name one whole item when a line has no unit ("2 eggs").
# Tried in this order against the food's portions.
COUNT_WORDS = ["medium", "large", "each", "whole", "small", "fruit", "item", "piece"]


def normalize_unit(text):
    """Return a unit's standard name: "Tbsp" -> "tablespoon", "cloves" -> "clove".

    Unknown words come back lowercase and singular, so count words like
    "clove" or "slice" can still be matched against portion names.
    Empty text returns None.
    """
    if text is None:
        return None
    word = str(text).strip().rstrip(".")
    if word == "":
        return None
    # Recipe shorthand where case matters.
    if word == "T":
        return "tablespoon"
    if word == "t":
        return "teaspoon"
    word = word.lower()
    if word in ALIASES:
        return ALIASES[word]
    if word in MASS_GRAMS or word in VOLUME_TSP:
        return word
    if word.endswith("ches") or word.endswith("shes") or word.endswith("oes"):
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def is_mass(unit):
    return unit in MASS_GRAMS


def is_volume(unit):
    return unit in VOLUME_TSP
