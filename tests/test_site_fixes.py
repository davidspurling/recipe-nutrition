"""Fixes made in a program rather than the TOML file: finding a food by its
words, then setting the food for a name or the grams in a unit."""
import pytest

from recipe_nutrition.calculate import Item, analyze
from recipe_nutrition.overrides import OverrideError, Overrides


# ------------------------------------------------------------ search
def descriptions(foods):
    return [food.description for food in foods]


def test_search_needs_every_word(db):
    assert descriptions(db.search("butter stick")) == ["Butter, stick, unsalted"]


def test_search_shortest_first(db):
    assert descriptions(db.search("butter")) == ["Butter, without salt", "Butter, stick, unsalted"]


def test_search_ignores_case_plurals_and_punctuation(db):
    assert descriptions(db.search("EGGS,")) == ["Egg, whole, raw", "Eggnog"]     # starts with "egg" first
    assert descriptions(db.search("tomatoes")) == ["Tomatoes, canned"]


def test_search_limit_and_nothing(db):
    assert len(db.search("butter", limit=1)) == 1
    assert db.search("") == []
    assert db.search("  %  ") == []
    assert db.search("caviar") == []


# ------------------------------------------------------------ set_food / set_size
def test_set_food_replaces_the_match(db):
    overrides = Overrides()
    overrides.set_food("  Flour. ", 6)
    result = analyze([Item(name="flour", quantity=1, unit="cup", fdc_id=1, text="1 cup flour")], db, overrides)
    assert result.lines[0].fdc_id == 6
    assert result.lines[0].description == "Cheese, cheddar"


def test_set_food_counts_an_unmatched_name(db):
    item = Item(name="Mrs. Dash", quantity=100, unit="g", text="100 g Mrs. Dash")
    assert analyze([item], db).lines[0].reason == "no USDA match"
    overrides = Overrides()
    overrides.set_food("mrs. dash", 7)
    assert analyze([item], db, overrides).lines[0].counted


def test_set_size_weighs_a_can(db):
    item = Item(name="tomatoes", quantity=2, unit="cans", fdc_id=7, text="2 cans tomatoes")
    assert not analyze([item], db).lines[0].counted
    overrides = Overrides()
    overrides.set_size(7, "can", 411)
    line = analyze([item], db, overrides).lines[0]
    assert line.counted and line.grams == pytest.approx(822)


def test_set_size_one_item(db):
    overrides = Overrides()
    overrides.set_size(7, "count", 120)
    line = analyze([Item(name="tomatoes", quantity=3, fdc_id=7, text="3 tomatoes")], db, overrides).lines[0]
    assert line.counted and line.grams == pytest.approx(360)


@pytest.mark.parametrize("call", [
    lambda o: o.set_food("", 1),
    lambda o: o.set_food("flour", "1"),
    lambda o: o.set_size("7", "can", 411),
    lambda o: o.set_size(7, "can", 0),
])
def test_bad_fixes_fail(call):
    with pytest.raises(OverrideError):
        call(Overrides())
