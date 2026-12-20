import sqlite3

import pytest

from recipe_nutrition.foods import FoodDatabase
from recipe_nutrition.usda_import import SCHEMA

FOODS = [
    (1, "sr_legacy_food", "Flour, wheat, all-purpose"),
    (2, "foundation_food", "Butter, stick, unsalted"),
    (3, "sr_legacy_food", "Butter, without salt"),
    (4, "sr_legacy_food", "Egg, whole, raw"),
    (5, "survey_fndds_food", "Milk, whole"),
    (6, "foundation_food", "Cheese, cheddar"),
    (7, "sr_legacy_food", "Tomatoes, canned"),
    (8, "survey_fndds_food", "Lime, raw"),
    (9, "survey_fndds_food", "Eggnog"),
    # USDA lists some foods twice, one copy with no values.
    (10, "foundation_food", "Pasta, dry, whole grain, spaghetti"),
    (11, "foundation_food", "Pasta, dry, whole grain, spaghetti "),
    (12, "foundation_food", "Oil, olive, extra virgin"),
    (13, "sr_legacy_food", "Oil, olive, salad or cooking"),
    (14, "foundation_food", "Beans, cannellini, canned"),
]
NUTRIENTS = [
    (1008, "Energy", "KCAL"),
    (2047, "Energy (Atwater General Factors)", "KCAL"),
    (2048, "Energy (Atwater Specific Factors)", "KCAL"),
    (1003, "Protein", "G"),
    (1004, "Total lipid (fat)", "G"),
    (1005, "Carbohydrate, by difference", "G"),
    (1093, "Sodium, Na", "MG"),
]
# Per 100 g.
FOOD_NUTRIENTS = [
    (1, 1008, 364), (1, 1003, 10), (1, 1004, 1), (1, 1005, 76), (1, 1093, 2),
    (2, 1003, 1), (2, 1004, 81), (2, 1005, 0),
    (3, 1008, 717), (3, 1003, 0.85), (3, 1004, 81), (3, 1005, 0.06), (3, 1093, 11),
    (4, 1008, 143), (4, 1003, 12.6), (4, 1004, 9.5), (4, 1005, 0.7), (4, 1093, 142),
    (5, 2047, 61), (5, 1003, 3.3), (5, 1004, 3.2), (5, 1005, 4.8), (5, 1093, 43),
    (6, 1008, 403), (6, 1003, 25), (6, 1004, 33), (6, 1005, 1.3), (6, 1093, 621),
    (7, 1008, 32), (7, 1003, 1), (7, 1004, 0.3), (7, 1005, 7), (7, 1093, 9),
    (8, 1008, 30),
    (11, 2047, 376), (11, 1093, 5),
    (12, 1093, 2),
    (13, 1008, 884), (13, 1004, 100), (13, 1093, 2),
    (14, 2048, 112), (14, 2047, 115), (14, 1093, 164),
]
# fdc_id, amount, unit, description, modifier, gram_weight
PORTIONS = [
    (1, 1.0, "undetermined", None, "cup", 125.0),
    (3, 1.0, "undetermined", None, "tbsp", 14.2),
    (3, 1.0, "undetermined", None, "cup", 227.0),
    (3, 1.0, "undetermined", None, "stick", 113.0),
    (4, 1.0, "undetermined", None, "large", 50.0),
    (4, 1.0, "undetermined", None, "medium", 44.0),
    (5, None, "undetermined", "1 cup", "10205", 244.0),
    (5, None, "undetermined", "Quantity not specified", "90000", 244.0),
    (6, 1.0, "cup", None, "shredded", 105.0),
    (8, None, "undetermined", "1 lime", "60813", 67.0),
    (13, 1.0, "undetermined", None, "tablespoon", 13.5),
]


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "fdc.sqlite"
    conn = sqlite3.connect(path)
    conn.executescript(SCHEMA)
    conn.executemany("INSERT INTO food VALUES (?, ?, ?, 'test')", FOODS)
    conn.executemany("INSERT INTO nutrient VALUES (?, ?, ?)", NUTRIENTS)
    conn.executemany("INSERT INTO food_nutrient VALUES (?, ?, ?)", FOOD_NUTRIENTS)
    conn.executemany("INSERT INTO portion VALUES (?, ?, ?, ?, ?, ?)", PORTIONS)
    conn.commit()
    conn.close()
    database = FoodDatabase(str(path))
    yield database
    database.close()
