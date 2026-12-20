import pytest

from recipe_nutrition.foods import make_portion
from recipe_nutrition.units import normalize_unit


@pytest.mark.parametrize("text, expected", [
    ("Tbsp", "tablespoon"),
    ("T", "tablespoon"),
    ("Tbls", "tablespoon"),
    ("ribs", "stalk"),
    ("t", "teaspoon"),
    ("tsp.", "teaspoon"),
    ("cups", "cup"),
    ("fluid_ounce", "fluid ounce"),
    ("cloves", "clove"),
    ("slices", "slice"),
    ("bunches", "bunch"),
    ("boxes", "box"),
    ("large clove", "clove"),
    ("small boxes", "box"),
    ("oz package", "ounce"),
    ("oz tubs", "ounce"),
    ("fl oz", "fluid ounce"),
    ("medium-sized", "medium"),
    ("large", "large"),
    ("", None),
    (None, None),
])
def test_normalize_unit(text, expected):
    assert normalize_unit(text) == expected


def test_sr_legacy_portion_uses_modifier():
    portion = make_portion(1.0, "undetermined", None, "cup, chopped", 160.0)
    assert portion.words == ["cup"]
    assert portion.grams == 160.0


def test_foundation_portion_joins_unit_and_modifier():
    portion = make_portion(0.5, "cup", None, "shredded", 52.5)
    assert portion.words == ["cup", "shredded"]
    assert portion.grams == 105.0


def test_fndds_portion_reads_count_from_description():
    portion = make_portion(None, "undetermined", "1/2 cup, NFS", "10205", 122.0)
    assert portion.words == ["cup"]
    assert portion.grams == 244.0


def test_fndds_portion_without_count_is_skipped():
    assert make_portion(None, "undetermined", "Quantity not specified", "90000", 85.0) is None


def test_portion_with_amount_per_several_items():
    portion = make_portion(4.0, "undetermined", None, "oz", 113.4)
    assert portion.words == ["ounce"]
    assert portion.grams == pytest.approx(28.35)


def test_portion_words_stop_at_a_bracket():
    portion = make_portion(1.0, "undetermined", None, 'large (2-1/4 per lb, approx 3-3/4" long)', 164.0)
    assert portion.words == ["large"]


def test_portion_words_keep_two_words_without_a_comma():
    portion = make_portion(1.0, "undetermined", None, "cup slices", 133.0)
    assert portion.words == ["cup", "slice"]
