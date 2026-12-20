"""Turn an amount of a food into grams."""
import re

from recipe_nutrition.units import (
    COUNT_WORDS,
    MASS_GRAMS,
    SIZE_WORDS,
    VOLUME_TSP,
    is_mass,
    is_volume,
    normalize_unit,
)

# Words in a portion's text that say nothing about how the food is cut.
FILLER_WORDS = {"a", "and", "for", "in", "no", "not", "of", "or", "the", "to", "with"}


def text_words(text):
    """The lowercase words of text, for matching a line against portions."""
    return set(re.findall(r"[a-z]+", (text or "").lower()))


class NotCounted(Exception):
    """This amount can't be turned into grams; the message says why."""


def to_grams(quantity, unit, portions, override_grams=None, item_words=(), line_words=()):
    """Return (grams, how) for quantity of unit, or raise NotCounted.

    unit: a standard unit name from units.normalize_unit, or None for a
        plain count ("2 eggs").
    portions: the food's Portions from FoodDatabase.portions.
    override_grams: {unit or "count": grams in one} from the override
        table; checked first.
    item_words: extra counting words for a plain count, e.g. "lime" for
        "1 lime", tried after units.COUNT_WORDS.
    line_words: the words of the recipe line (text_words). Among portions
        in the same unit, one whose words match the line wins: "1 cup
        shredded cheddar" takes "cup, shredded", not "cup, diced".
    how: a short note on the conversion used, for checking results.
    """
    if quantity is None:
        raise NotCounted("no amount")
    quantity = float(quantity)

    key = unit if unit is not None else "count"
    if override_grams and key in override_grams:
        return quantity * override_grams[key], f"override: {override_grams[key]} g per {key}"

    if is_mass(unit):
        return quantity * MASS_GRAMS[unit], unit

    if is_volume(unit):
        for other, grams in (override_grams or {}).items():
            # "4 tbsp peanuts" when the table gives grams per cup.
            if is_volume(other):
                each = grams / VOLUME_TSP[other] * VOLUME_TSP[unit]
                return quantity * each, f"override: {grams} g per {other}, converted"
        return volume_to_grams(quantity, unit, portions, line_words)

    if unit is None:
        portion = find_count_portion(portions, COUNT_WORDS + list(item_words))
        if portion is not None:
            return quantity * portion.grams, f"USDA portion: {portion.text}"
        raise NotCounted("no amount per item in USDA portions")

    portion = find_portion(portions, unit, line_words)
    if portion is not None:
        return quantity * portion.grams, f"USDA portion: {portion.text}"

    if unit in SIZE_WORDS:
        # "1 large avocado" when USDA has only "1 avocado" or "medium".
        if override_grams and "count" in override_grams:
            each = override_grams["count"]
            return quantity * each, f"override: {each} g per count (no '{unit}' size)"
        portion = find_count_portion(portions, COUNT_WORDS + list(item_words))
        if portion is not None:
            return quantity * portion.grams, f"USDA portion: {portion.text} (no '{unit}' size)"
    raise NotCounted(f"no USDA portion for '{unit}'")


def volume_to_grams(quantity, unit, portions, line_words=()):
    """Use the food's own portion in that unit, else any volume portion."""
    portion = find_portion(portions, unit, line_words)
    if portion is not None:
        return quantity * portion.grams, f"USDA portion: {portion.text}"
    for portion in portions:
        other = portion.words[0]
        if is_volume(other):
            grams_per_tsp = portion.grams / VOLUME_TSP[other]
            grams = quantity * VOLUME_TSP[unit] * grams_per_tsp
            return grams, f"USDA portion: {portion.text}, converted from {other}"
    raise NotCounted(f"no USDA volume portion for '{unit}'")


def find_portion(portions, word, line_words=()):
    """First portion whose first word is word, else whose second word is.

    Among portions whose first word is word, the first one that shares a
    word with the line (line_words) wins, else the first one.
    The second word counts only after a word that is not a unit: "each
    large" is a large one, but "cup slices" is not a slice.
    """
    first_matches = [portion for portion in portions if portion.words[0] == word]
    for portion in first_matches:
        describing = set()
        for text_word in text_words(portion.text) - FILLER_WORDS - {word}:
            unit_word = normalize_unit(text_word)
            if not is_volume(unit_word) and not is_mass(unit_word):
                describing.add(text_word)
        if describing & set(line_words):
            return portion
    if first_matches:
        return first_matches[0]
    for portion in portions:
        first = portion.words[0]
        if len(portion.words) > 1 and portion.words[1] == word and not is_volume(first) and not is_mass(first):
            return portion
    return None


def find_count_portion(portions, words):
    """The portion for one whole item, trying words in order.

    Every word of the portion must be a counting word, so "medium" and
    "each large" count but "medium single serving bag" does not.
    """
    allowed = set(words)
    for word in words:
        for portion in portions:
            if word in portion.words and set(portion.words) <= allowed:
                return portion
    return None
