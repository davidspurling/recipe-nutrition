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
    "tbls": "tablespoon",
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
    "pkg": "package",
    "pkgs": "package",
    "pk": "package",
    "pkt": "packet",
    "env": "envelope",
    "rib": "stalk",       # "2 ribs celery"
    "ribs": "stalk",
}

# Units that hold a given amount: "1 can (15 oz)" means 15 oz in each can.
CONTAINER_UNITS = {
    "bag", "bottle", "box", "can", "carton", "container", "envelope",
    "jar", "package", "packet", "pouch", "stick", "tub",
}

# Words that name one whole item when a line has no unit ("2 eggs").
# Tried in this order against the food's portions.
COUNT_WORDS = ["medium", "large", "each", "whole", "small", "fruit", "item", "piece"]

# Sizes of one item: "1 large onion". When the food has no portion of that
# size, one item of any size is used, with a note.
SIZE_WORDS = {"small", "medium", "large", "jumbo"}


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
    # "9 oz tub" (the parser's "oz tubs"): the weight is the amount.
    # "large clove", "small boxes": the last word is the unit.
    parts = word.split()
    if len(parts) > 1 and parts[0] not in ("fl", "fluid"):
        first = singular(parts[0])
        if first in MASS_GRAMS or first in VOLUME_TSP:
            return first
        return normalize_unit(parts[-1])
    # "medium-sized" is a size word.
    for ending in ("-sized", "-size"):
        if word.endswith(ending) and word[: -len(ending)] in SIZE_WORDS:
            return word[: -len(ending)]
    return singular(word)


def singular(word):
    if word in ALIASES:
        return ALIASES[word]
    if word in MASS_GRAMS or word in VOLUME_TSP:
        return word
    for ending in ("ches", "shes", "xes", "oes"):
        if word.endswith(ending):
            return word[:-2]
    if word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def is_mass(unit):
    return unit in MASS_GRAMS


def is_volume(unit):
    return unit in VOLUME_TSP
