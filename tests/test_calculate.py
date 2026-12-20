import pytest

from recipe_nutrition.calculate import Item, analyze
from recipe_nutrition.overrides import Override, Overrides, Part


def test_totals_and_per_serving(db):
    items = [
        Item(name="flour", quantity=2, unit="cups", fdc_id=1, text="2 cups flour"),
        Item(name="eggs", quantity=2, unit="large", fdc_id=4, text="2 large eggs"),
    ]
    result = analyze(items, db, servings=4)

    # 250 g flour at 364 kcal/100 g + 100 g egg at 143.
    assert result.totals["energy_kcal"] == pytest.approx(910 + 143)
    assert result.totals["sodium_mg"] == pytest.approx(5 + 142)
    assert result.per_serving["energy_kcal"] == pytest.approx((910 + 143) / 4)
    assert result.not_counted == []


def test_energy_falls_back_to_atwater(db):
    result = analyze([Item(name="milk", quantity=1, unit="cup", fdc_id=5)], db)
    assert result.totals["energy_kcal"] == pytest.approx(61 * 2.44)


def test_energy_computed_when_food_has_none(db):
    # Foundation butter has no energy value; portions come from SR butter.
    overrides = Overrides(foods={"butter": Override(portions_from=3)})
    result = analyze([Item(name="butter", quantity=1, unit="tbsp", fdc_id=2)], db, overrides)

    line = result.lines[0]
    assert line.counted
    assert line.grams == pytest.approx(14.2)
    expected = (9 * 81 + 4 * 1 + 4 * 0) * 0.142
    assert result.totals["energy_kcal"] == pytest.approx(expected)
    assert "calories worked out from fat, protein and carbs" in line.notes
    # Foundation butter has no sodium, so the total is marked incomplete.
    assert result.incomplete["sodium_mg"] == ["butter"]


def test_twin_portions_work_for_any_name(db):
    overrides = Overrides(twins={2: 3})
    items = [
        Item(name="unsalted butter", quantity=1, unit="stick", fdc_id=2),
        Item(name="cold butter", quantity=2, unit="tbsp", fdc_id=2),
    ]
    result = analyze(items, db, overrides)
    assert [line.grams for line in result.lines] == [113.0, pytest.approx(28.4)]


def test_twin_not_in_database_fails(db):
    overrides = Overrides(twins={2: 999})
    with pytest.raises(ValueError, match="twin of 2: food 999"):
        analyze([Item(name="butter", quantity=1, unit="tbsp", fdc_id=2)], db, overrides)


def test_count_by_the_food_name(db):
    # FNDDS lime has no "medium" or "large", only "1 lime".
    result = analyze([Item(name="limes", quantity=2, fdc_id=8)], db)
    assert result.lines[0].grams == 134.0


def test_count_with_no_matching_portion(db):
    result = analyze([Item(name="tomatoes", quantity=1, fdc_id=7)], db)
    assert result.lines[0].reason == "no amount per item in USDA portions"


def test_pinch_is_a_volume(db):
    result = analyze([Item(name="flour", quantity=1, unit="pinch", fdc_id=1)], db)
    assert result.lines[0].grams == pytest.approx(125 / 48 / 16)


def test_override_replaces_the_match(db):
    overrides = Overrides(foods={"flour": Override(fdc_id=1)})
    result = analyze([Item(name="Flour", quantity=1, unit="cup", fdc_id=6)], db, overrides)
    assert result.lines[0].description == "Flour, wheat, all-purpose"
    assert result.lines[0].grams == 125.0


def test_range_uses_the_middle(db):
    result = analyze([Item(name="flour", quantity=1, quantity_max=3, unit="cup", fdc_id=1)], db)
    assert result.lines[0].grams == 250.0
    assert "range: used the middle" in result.lines[0].notes


def test_per_item_size(db):
    item = Item(name="tomatoes", quantity=2, unit="can", per_item_quantity=14.5, per_item_unit="oz", fdc_id=7)
    result = analyze([item], db)
    assert result.lines[0].grams == pytest.approx(2 * 14.5 * 28.3495, abs=0.01)


def test_lines_not_counted_say_why(db):
    items = [
        Item(name="salt", fdc_id=1, text="salt to taste"),
        Item(name="cool whip", quantity=1, unit="cup", text="1 cup cool whip"),
        Item(name="flour", quantity=1, unit="can", fdc_id=1, text="1 can flour"),
    ]
    result = analyze(items, db)

    reasons = [line.reason for line in result.not_counted]
    assert reasons == ["no amount", "no USDA match", "no USDA portion for 'can'"]
    assert result.totals["energy_kcal"] == 0


def test_override_with_unknown_food_fails(db):
    overrides = Overrides(foods={"flour": Override(fdc_id=999)})
    with pytest.raises(ValueError, match="food 999 is not in the database"):
        analyze([Item(name="flour", quantity=1, unit="cup")], db, overrides)


def test_servings_must_be_positive(db):
    with pytest.raises(ValueError):
        analyze([], db, servings=0)


def test_twin_fills_missing_nutrients(db):
    # Foundation butter (2) has no energy or sodium; SR butter (3) has both.
    overrides = Overrides(twins={2: 3})
    result = analyze([Item(name="butter", quantity=1, unit="tbsp", fdc_id=2)], db, overrides)

    line = result.lines[0]
    assert line.nutrients["energy_kcal"] == pytest.approx(717 * 0.142)
    assert line.nutrients["sodium_mg"] == pytest.approx(11 * 0.142)
    # The food's own values still win.
    assert line.nutrients["fat_g"] == pytest.approx(81 * 0.142)
    assert line.nutrients["protein_g"] == pytest.approx(1 * 0.142)
    assert "from the twin food: calories, sodium_mg" in line.notes
    assert "sodium_mg" not in result.incomplete


def test_food_size_gives_grams_per_can(db):
    overrides = Overrides(sizes={7: {"can": 411.0}})
    result = analyze([Item(name="diced tomatoes", quantity=2, unit="cans", fdc_id=7)], db, overrides)
    assert result.lines[0].grams == 822.0


def test_recipe_size_beats_food_size(db):
    overrides = Overrides(sizes={7: {"can": 411.0}})
    item = Item(name="tomatoes", quantity=1, unit="can", per_item_quantity=28, per_item_unit="oz", fdc_id=7)
    result = analyze([item], db, overrides)
    assert result.lines[0].grams == pytest.approx(28 * 28.3495, abs=0.01)


def test_name_grams_beat_food_size(db):
    overrides = Overrides(
        foods={"rotel": Override(grams={"can": 283.0})},
        sizes={7: {"can": 411.0}},
    )
    result = analyze([Item(name="Rotel", quantity=1, unit="can", fdc_id=7)], db, overrides)
    assert result.lines[0].grams == 283.0


# Food 1 stands in for "raw" (cup 125 g), food 5 for "cooked" (cup 244 g).
RAW_OR_COOKED = Overrides(foods={"rice": Override(fdc_id=1, volume_fdc_id=5)})


@pytest.mark.parametrize("item, expected", [
    (Item(name="rice", quantity=1, unit="cup", text="1 cup rice"), 5),
    (Item(name="rice", quantity=1, unit="lb", text="1 lb rice"), 1),
    (Item(name="rice", quantity=1, unit="cup", text="1 cup uncooked rice"), 1),
    (Item(name="rice", quantity=1, unit="cup", text="1 cup dry rice"), 1),
    (Item(name="rice", quantity=8, unit="oz", text="8 oz cooked rice"), 5),
    (Item(name="rice", quantity=4, unit="cup", text="4 cups cooked rice (or 1 cup raw)"), 5),
])
def test_raw_by_weight_cooked_by_volume(db, item, expected):
    line = analyze([item], db, RAW_OR_COOKED).lines[0]
    assert line.fdc_id == expected
    assert ("counted as cooked" in line.notes) == (expected == 5)


COOKED_ONLY = Overrides(foods={"macaroni": Override(fdc_id=1, cooked_fdc_id=5)})


@pytest.mark.parametrize("text, expected", [
    ("2 cups macaroni", 1),             # by volume, still dry
    ("2 cups uncooked macaroni", 1),
    ("2 cups cooked macaroni", 5),
    ("8 oz macaroni", 1),
])
def test_cooked_food_only_when_the_line_says_cooked(db, text, expected):
    item = Item(name="macaroni", quantity=2, unit="cup", text=text)
    line = analyze([item], db, COOKED_ONLY).lines[0]
    assert line.fdc_id == expected


BY_TEXT = Overrides(foods={"ground beef": Override(fdc_id=1, if_line_has={"95%": 4, "80/20": 6})})


@pytest.mark.parametrize("text, expected", [
    ("1 lb ground beef", 1),
    ("1 lb ground beef (95% lean)", 4),
    ("1 lb ground beef, 80/20", 6),
    ("1 lb 80/20 ground beef (or 95% lean)", 6),    # the first one in the line wins
])
def test_text_in_the_line_picks_the_food(db, text, expected):
    item = Item(name="ground beef", quantity=1, unit="lb", text=text)
    line = analyze([item], db, BY_TEXT).lines[0]
    assert line.fdc_id == expected


def test_name_with_trailing_period_finds_override(db):
    line = analyze([Item(name="rice.", quantity=1, unit="cup")], db, RAW_OR_COOKED).lines[0]
    assert line.fdc_id == 5


def test_drained_can_uses_drained_weight_not_net_weight(db):
    overrides = Overrides(sizes={7: {"can": 260.0}})
    item = Item(name="beans", quantity=2, unit="cans", per_item_quantity=15, per_item_unit="oz", fdc_id=7,
                text="2 cans (15 oz) beans, drained")
    line = analyze([item], db, overrides).lines[0]
    assert line.grams == 520.0
    assert "drained" in line.how


def test_drained_can_without_can_weight_uses_net_weight(db):
    item = Item(name="beans", quantity=1, unit="can", per_item_quantity=15, per_item_unit="oz", fdc_id=7,
                text="1 can (15 oz) beans, drained")
    line = analyze([item], db, Overrides()).lines[0]
    assert line.grams == pytest.approx(15 * 28.3495, abs=0.01)


LIME_PARTS = Overrides(parts={8: {"zest": Part(fdc_id=1, grams=4.0), "juice": Part(fdc_id=2, grams=44.0)}})


@pytest.mark.parametrize("text, fdc_id, grams", [
    ("1 lime, juiced", 2, 44.0),
    ("zest of 2 limes", 1, 8.0),
    ("1 lime, zest and juice", 1, 4.0),
    ("2 limes", 8, 134.0),
])
def test_parts_of_a_fruit(db, text, fdc_id, grams):
    quantity = 2 if "2" in text else 1
    item = Item(name="lime", quantity=quantity, unit=None, fdc_id=8, text=text)
    line = analyze([item], db, LIME_PARTS).lines[0]
    assert line.fdc_id == fdc_id
    assert line.grams == grams


def test_atwater_specific_beats_general(db):
    result = analyze([Item(name="cannellini beans", quantity=100, unit="g", fdc_id=14)], db)
    assert result.totals["energy_kcal"] == pytest.approx(112)


def test_empty_food_uses_its_copy_with_values(db):
    # 10 has no values; 11 has the same description (and a trailing space).
    item = Item(name="whole wheat spaghetti", quantity=200, unit="g", fdc_id=10)
    line = analyze([item], db).lines[0]

    assert line.counted
    assert line.nutrients["energy_kcal"] == pytest.approx(376 * 2)
    assert "USDA lists this food twice: values from FDC 11" in line.notes


def test_food_with_no_calories_is_not_counted(db):
    # Counting it would add 0 kcal and look fine.
    item = Item(name="extra virgin olive oil", quantity=30, unit="g", fdc_id=12)
    result = analyze([item], db)

    line = result.lines[0]
    assert not line.counted
    assert line.reason == "USDA has no calories for Oil, olive, extra virgin (FDC 12)"
    assert result.totals["energy_kcal"] == 0


def test_food_with_no_calories_uses_its_twin(db):
    overrides = Overrides(twins={12: 13})
    item = Item(name="extra virgin olive oil", quantity=2, unit="tablespoons", fdc_id=12)
    line = analyze([item], db, overrides).lines[0]

    assert line.counted
    assert line.grams == pytest.approx(27)
    assert line.nutrients["energy_kcal"] == pytest.approx(884 * 0.27)


def test_override_cup_converts_to_spoons(db):
    overrides = Overrides(sizes={7: {"cup": 160.0}})
    line = analyze([Item(name="tomatoes", quantity=4, unit="tbsp", fdc_id=7)], db, overrides).lines[0]
    assert line.grams == pytest.approx(40)
