import pytest

from recipe_nutrition.foods import Portion, make_portion
from recipe_nutrition.grams import NotCounted, to_grams


def test_mass_needs_no_portion(db):
    grams, how = to_grams(1, "pound", [])
    assert grams == pytest.approx(453.59, abs=0.01)
    assert how == "pound"


def test_volume_uses_matching_portion(db):
    grams, _ = to_grams(2, "cup", db.portions(1))
    assert grams == 250.0


def test_volume_converts_from_another_volume_portion(db):
    # Flour has only a cup portion: 1 tbsp = 1/16 cup.
    grams, how = to_grams(1, "tablespoon", db.portions(1))
    assert grams == pytest.approx(125 / 16)
    assert "converted from cup" in how


def test_named_measure(db):
    grams, _ = to_grams(1, "stick", db.portions(3))
    assert grams == 113.0


def test_size_word(db):
    grams, _ = to_grams(2, "large", db.portions(4))
    assert grams == 100.0


def test_plain_count_tries_medium_first(db):
    grams, _ = to_grams(2, None, db.portions(4))
    assert grams == 88.0


def test_override_grams_come_first(db):
    grams, how = to_grams(2, "cup", db.portions(1), {"cup": 120.0})
    assert grams == 240.0
    assert how.startswith("override")


def test_unknown_measure_is_not_counted(db):
    with pytest.raises(NotCounted, match="no USDA portion for 'can'"):
        to_grams(1, "can", db.portions(1))


def test_volume_with_no_volume_portion_is_not_counted(db):
    with pytest.raises(NotCounted, match="no USDA volume portion"):
        to_grams(1, "cup", db.portions(4)[:1])


def test_no_amount_is_not_counted(db):
    with pytest.raises(NotCounted, match="no amount"):
        to_grams(None, None, db.portions(1))


def test_word_after_a_unit_is_not_a_measure():
    # "50 pecan halves" must not use the "cup slices" / "cup, halves" weight.
    portions = [make_portion(1.0, "undetermined", None, "cup slices", 133.0)]
    with pytest.raises(NotCounted):
        to_grams(50, "slice", portions)


def test_word_after_each_is_a_measure():
    portions = [make_portion(1.0, "each", None, "large", 230.0)]
    grams, _ = to_grams(1, "large", portions)
    assert grams == 230.0


def test_count_ignores_portions_with_other_words():
    # FNDDS pretzels: "1 medium single serving bag" is not one pretzel.
    portions = [make_portion(None, "undetermined", "1 medium single serving bag", "64000", 57.0)]
    with pytest.raises(NotCounted, match="no amount per item"):
        to_grams(50, None, portions)


def test_count_by_item_word():
    portions = [make_portion(None, "undetermined", "1 lime", "60813", 67.0)]
    grams, _ = to_grams(2, None, portions, item_words=["lime"])
    assert grams == 134.0


def test_size_without_that_portion_uses_one_item():
    portions = [make_portion(None, "undetermined", "1 avocado", "60813", 150.0)]
    grams, how = to_grams(1, "large", portions, item_words=["avocado"])
    assert grams == 150.0
    assert "no 'large' size" in how


def test_size_word_uses_count_override():
    grams, how = to_grams(1, "large", [], {"count": 14.0})
    assert grams == 14.0
    assert "no 'large' size" in how


def test_line_words_pick_matching_portion():
    portions = [
        Portion(words=["cup"], grams=132.0, text="cup, diced"),
        Portion(words=["cup"], grams=113.0, text="cup, shredded"),
    ]
    assert to_grams(1, "cup", portions, line_words={"shredded", "cheddar"})[0] == 113.0
    assert to_grams(1, "cup", portions, line_words={"cheddar"})[0] == 132.0


def test_filler_words_do_not_pick_a_portion():
    portions = [
        Portion(words=["cup"], grams=140.0, text="cup, chopped or diced"),
        Portion(words=["cup"], grams=100.0, text="cup, shredded"),
    ]
    assert to_grams(1, "cup", portions, line_words={"or", "chicken"})[0] == 140.0


def test_unit_words_do_not_pick_a_portion():
    portions = [
        Portion(words=["cup"], grams=120.0, text="cup, whipped"),
        Portion(words=["cup"], grams=238.0, text="cup, fluid (yields 2 cups whipped)"),
    ]
    assert to_grams(2, "cup", portions, line_words={"cups", "heavy", "cream"})[0] == 240.0


def test_the_unit_word_itself_does_not_pick_a_portion():
    portions = [
        Portion(words=["head"], grams=1248.0, text='head, large (about 7" dia)'),
        Portion(words=["head"], grams=714.0, text='head, small (about 4-1/2" dia)'),
    ]
    assert to_grams(1, "head", portions, line_words={"small", "head", "cabbage"})[0] == 714.0
