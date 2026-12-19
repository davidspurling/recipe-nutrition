"""Custom foods typed in from a nutrition label. Made-up label values."""
import pytest

from recipe_nutrition.calculate import Item, analyze
from recipe_nutrition.custom import CustomFoodError, from_label, parse_serving
from recipe_nutrition.overrides import OverrideError, Overrides, load_overrides

LABEL = {"calories": 60, "fat_g": 3, "saturated_fat_g": 2, "carbs_g": 7, "fiber_g": 0, "sugars_g": 6,
         "protein_g": 1, "sodium_mg": 15, "cholesterol_mg": 5}


def syrup():
    """Made up: 2 tbsp (30 g) of a sauce."""
    return from_label("Test Sauce", 30, "2 tbsp (30 g)", **LABEL)


def cocoa():
    """Made up: one 28 g packet of a drink mix."""
    return from_label("Test Cocoa Mix", 28, "1 packet", calories=112, fat_g=2, protein_g=1)


def analyze_with(food, item, db):
    overrides = Overrides()
    overrides.set_custom_food(item.name, food)
    return analyze([item], db, overrides).lines[0]


# ------------------------------------------------------------ from_label
def test_label_values_per_100g():
    food = syrup()
    assert food.per_100g["energy_kcal"] == pytest.approx(200)
    assert food.per_100g["fat_g"] == pytest.approx(10)
    assert food.per_100g["sodium_mg"] == pytest.approx(50)
    assert food.unit == "tablespoon"
    assert food.unit_grams == pytest.approx(15)


def test_missing_label_values_are_left_out():
    food = cocoa()
    assert set(food.per_100g) == {"energy_kcal", "fat_g", "protein_g"}


@pytest.mark.parametrize("serving, count, unit", [
    ("2 tbsp", 2, "tablespoon"),
    ("1/4 cup (60 ml)", 0.25, "cup"),
    ("1 1/2 cups", 1.5, "cup"),
    ("1 packet", 1, "packet"),
    ("packet", 1, "packet"),
    ("3 cookies (30 g)", 3, "cookie"),
    ("1 oz", 1, "ounce"),
    ("8 fl oz", 8, "fluid ounce"),
])
def test_parse_serving(serving, count, unit):
    assert parse_serving("test", serving) == (pytest.approx(count), unit)


@pytest.mark.parametrize("args, values, message", [
    (("", 30), {"calories": 1}, "name is empty"),
    (("Test", 0), {"calories": 1}, "serving size"),
    (("Test", "30"), {"calories": 1}, "serving size"),
    (("Test", 30), {}, "calories are required"),
    (("Test", 30), {"calories": -1}, "calories must be"),
    (("Test", 30), {"calories": 1, "fat_g": "lots"}, "fat_g must be"),
    (("Test", 30), {"calories": 1, "vitamin_c": 2}, "unknown label values"),
    (("Test", 30, "2"), {"calories": 1}, "needs a unit"),
    (("Test", 30, "0 tbsp"), {"calories": 1}, "more than 0"),
])
def test_bad_labels_fail(args, values, message):
    with pytest.raises(CustomFoodError, match=message):
        from_label(*args, **values)


# ------------------------------------------------------------ counting
def test_counts_by_weight(db):
    line = analyze_with(syrup(), Item(name="sauce", quantity=60, unit="g", text="60 g sauce"), db)
    assert line.counted and line.grams == pytest.approx(60)
    assert line.nutrients["energy_kcal"] == pytest.approx(120)
    assert line.custom == "Test Sauce" and line.description == "Test Sauce" and line.fdc_id is None
    assert "from a nutrition label" in line.notes


def test_counts_by_the_label_serving(db):
    line = analyze_with(syrup(), Item(name="sauce", quantity=4, unit="tbsp", text="4 tbsp sauce"), db)
    assert line.grams == pytest.approx(60)


def test_volume_serving_converts_other_volumes(db):
    line = analyze_with(syrup(), Item(name="sauce", quantity=1, unit="cup", text="1 cup sauce"), db)
    assert line.counted and line.grams == pytest.approx(240)      # 16 tbsp x 15 g
    assert line.how == "label serving: 2 tbsp (30 g), converted from tablespoon"


def test_item_serving_counts_items(db):
    food = cocoa()
    line = analyze_with(food, Item(name="cocoa mix", quantity=2, unit="packets", text="2 packets cocoa mix"), db)
    assert line.grams == pytest.approx(56)
    line = analyze_with(food, Item(name="cocoa mix", quantity=3, text="3 cocoa mix"), db)
    assert line.grams == pytest.approx(84)
    assert line.nutrients["energy_kcal"] == pytest.approx(336)


def test_unknown_unit_is_not_counted(db):
    line = analyze_with(cocoa(), Item(name="cocoa mix", quantity=1, unit="cup", text="1 cup cocoa mix"), db)
    assert not line.counted
    assert line.reason == "no label volume portion for 'cup'"


def test_range_and_size_of_each(db):
    line = analyze_with(syrup(), Item(name="sauce", quantity=2, quantity_max=4, unit="tbsp", text="2-4 tbsp"), db)
    assert line.grams == pytest.approx(45)
    item = Item(name="sauce", quantity=2, unit="jar", per_item_quantity=8, per_item_unit="oz", text="2 (8 oz) jars")
    assert analyze_with(syrup(), item, db).grams == pytest.approx(2 * 8 * 28.349523125)


def test_missing_values_make_the_total_incomplete(db):
    overrides = Overrides()
    overrides.set_custom_food("cocoa mix", cocoa())
    result = analyze([Item(name="cocoa mix", quantity=1, unit="packet", text="1 packet cocoa mix")], db, overrides)
    assert result.totals["energy_kcal"] == pytest.approx(112)
    assert "sodium_mg" in result.incomplete


def test_custom_food_replaces_a_usda_override(db):
    overrides = Overrides()
    overrides.set_food("sauce", 7)
    overrides.set_custom_food("Sauce.", syrup())
    line = analyze([Item(name="sauce", quantity=30, unit="g", fdc_id=7, text="30 g sauce")], db, overrides).lines[0]
    assert line.custom == "Test Sauce"


@pytest.mark.parametrize("call", [
    lambda o: o.set_custom_food(" ", syrup()),
    lambda o: o.set_custom_food("sauce", 7),
])
def test_bad_custom_fixes_fail(call):
    with pytest.raises(OverrideError):
        call(Overrides())


# ------------------------------------------------------------ TOML
def write(tmp_path, text):
    path = tmp_path / "overrides.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_custom_food_from_toml(tmp_path, db):
    path = write(tmp_path, """
[custom."Test Topping"]
serving_grams = 9
serving = "2 tbsp"
calories = 25
fat_g = 1.5
note = "made up"

[foods."whipped topping"]
custom = "test topping"
""")
    overrides = load_overrides(path)
    item = Item(name="whipped topping", quantity=1, unit="cup", text="1 cup whipped topping")
    line = analyze([item], db, overrides).lines[0]
    assert line.counted and line.grams == pytest.approx(72)
    assert line.nutrients["energy_kcal"] == pytest.approx(200)


@pytest.mark.parametrize("text, message", [
    ('[foods."x"]\ncustom = "nothing"\n', "not in a \\[custom\\] table"),
    ('[custom."T"]\nserving_grams = 9\ncalories = 1\n[foods."x"]\ncustom = "t"\nfdc_id = 1\n', "nothing else"),
    ('[custom."T"]\nserving_grams = 9\n', "calories are required"),
    ('[custom."T"]\nserving_grams = 9\ncalories = 1\nfiber = 2\n', "unknown label values"),
])
def test_bad_toml_custom_foods_fail(tmp_path, text, message):
    with pytest.raises(OverrideError, match=message):
        load_overrides(write(tmp_path, text))
