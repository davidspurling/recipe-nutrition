"""The 2026-12-20 EatRight cases against the real USDA database.

Skipped when usda_data/fdc.sqlite is not built (it is not in git). The
fdc_id in each Item is what ingredient-parser-nlp 2.11 matched.
"""
from pathlib import Path

import pytest

from recipe_nutrition.calculate import Item, analyze
from recipe_nutrition.foods import FoodDatabase
from recipe_nutrition.overrides import load_default_overrides, missing_foods

DB_PATH = Path(__file__).parent.parent / "usda_data" / "fdc.sqlite"
pytestmark = pytest.mark.skipif(not DB_PATH.is_file(), reason="usda_data/fdc.sqlite not built")


@pytest.fixture(scope="module")
def real_db():
    database = FoodDatabase(str(DB_PATH))
    yield database
    database.close()


def test_shipped_overrides_are_all_in_the_database(real_db):
    assert missing_foods(load_default_overrides(), real_db) == []


@pytest.mark.parametrize("item, fdc_id, kcal", [
    (Item("cherry tomatoes", 2, "cups", fdc_id=2709231, text="2 cups cherry or grape tomatoes"), 170457, 54),
    (Item("Dijon mustard", 1, "tablespoon", fdc_id=169256, text="1 tablespoon Dijon mustard"), 172234, 9),
    (Item("cannellini beans", 1, "can", per_item_quantity=15, per_item_unit="ounce", fdc_id=2644281,
          text="1 (15-ounce) can cannellini beans, drained and rinsed"), 2644287, 286),
    (Item("brown rice", 0.75, "cup", fdc_id=2512380, text="3/4 cup cooked brown rice"), 169704, 186),
    (Item("spaghetti", 8, "ounces", fdc_id=2709745, text="8 ounces spaghetti"), 169736, 841),
    (Item("lasagna noodles", 8, "ounces", fdc_id=2708811, text="8 ounces lasagna noodles"), 169736, 841),
    (Item("pasta", 1, "lb", fdc_id=2708357, text="1 lb pasta"), 169736, 1683),
    (Item("extra virgin olive oil", 2, "tablespoons", fdc_id=748608,
          text="2 tablespoons extra virgin olive oil"), 748608, 239),
    (Item("whole wheat spaghetti", 8, "oz", fdc_id=2758999, text="8 oz whole wheat spaghetti"), 2758999, 853),
    (Item("rice", 1, "cup", fdc_id=2708402, text="1 cup uncooked rice"), 168877, 675),
    (Item("rice", 0.5, "cup", fdc_id=2708402, text="1/2 cup uncooked rice"), 168877, 338),
    (Item("rice", 4, "cups", fdc_id=2708402, text="4 cups cooked rice"), 168878, 822),
    (Item("rice", 3, "cups", fdc_id=2708402, text="3 cups cooked rice"), 168878, 616),
    (Item("elbow macaroni", 2, "cups", fdc_id=2758998, text="2 cups uncooked elbow macaroni"), 169736, 905),
    (Item("elbow macaroni", 2, "cups", fdc_id=2758998, text="2 cups cooked elbow macaroni"), 169737, 386),
    (Item("pasta", 2, "cups", fdc_id=2708357, text="2 cups uncooked pasta"), 169736, 675),
    (Item("canned low-salt chicken", 15, "ounces", fdc_id=171609,
          text="15 ounces canned low-salt chicken, chopped"), 171110, 787),
    (Item("rolled oats", 0.75, "cup", fdc_id=175028, text="3/4 cup rolled oats"), 173904, 230),
    (Item("extra-lean ground beef", 1, "pound", fdc_id=2705854,
          text="1 pound extra-lean ground beef, 95% lean"), 171790, 621),
    (Item("extra-lean ground beef", 1, "pound", fdc_id=2705854, text="1 pound extra-lean ground beef"), 171790, 621),
    (Item("ground beef", 1, "lb", fdc_id=2705854, text="1 lb ground beef (80/20)"), 174036, 1152),
    (Item("ground beef", 1, "lb", fdc_id=2705854, text="1 lb ground beef"), 2705854, 1184),
    (Item("low-fat ricotta cheese", 0.5, "cup", fdc_id=2705756, text="1/2 cup low-fat ricotta cheese"), 171248, 170),
    (Item("fresh kale", 1.5, "cups", fdc_id=2709600, text="1 1/2 cups chopped fresh kale"), 323505, 11),
    (Item("crushed red pepper", 0.5, "teaspoon", fdc_id=170108, text="1/2 teaspoon crushed red pepper"), 170932, 3),
    (Item("whole-grain lasagna noodles", 9, None, fdc_id=2708824, text="9 whole-grain lasagna noodles"), 169738, 792),
    (Item("celery", 2, "ribs", fdc_id=2346405, text="2 ribs celery, chopped"), 2346405, 12),
    (Item("eggplant", 2.5, "cups", fdc_id=2685577, text="2 1/2 cups eggplant, cut into 1/2-inch cubes"), 2685577, 46),
    (Item("dried Italian herbs", 2, "teaspoons", text="2 teaspoons dried Italian herbs"), 171328, 5),
    (Item("ground oregano", 1, "teaspoon", fdc_id=2705854, text="1 teaspoon ground oregano"), 171328, 5),
    (Item("whole black peppercorns", 0.5, "teaspoon", text="1/2 teaspoon whole black peppercorns"), 170931, 4),
    (Item("garbanzo beans", 1, "can", per_item_quantity=16, per_item_unit="ounce", fdc_id=2644288,
          text="1 (16-ounce) can garbanzo beans, drained and rinsed"), 173801, 351),
    (Item("cremini mushrooms", 6, "cups", fdc_id=169242, text="6 cups cremini mushrooms, finely chopped"),
     168434, 95),
    (Item("fresh baby spinach", 2, "cups", fdc_id=1999632, text="2 cups fresh baby spinach"), 1999632, 12),
    (Item("dried Italian seasoning", 2, "tablespoons", text="2 tablespoons dried Italian seasoning"), 171328, 16),
])
def test_eatright_lines(real_db, item, fdc_id, kcal):
    line = analyze([item], real_db, load_default_overrides()).lines[0]
    assert line.counted, line.reason
    assert line.fdc_id == fdc_id
    assert line.nutrients["energy_kcal"] == pytest.approx(kcal, abs=1)


@pytest.mark.parametrize("item, fdc_id, kcal", [
    (Item("cornflakes", 1, "cup", text="1 cup cornflakes, crushed"), 2778062, 320),
    (Item("corn flakes", 2, "cups", text="2 cups corn flakes"), 2708453, 219),
    (Item("slider buns", 8, None, text="8 slider buns"), 2707657, 598),
    (Item("kidney", 1, "can", text="1 can kidney, drained"), 174285, 330),
    (Item("chicken breasts", 2, None, text="2 chicken breasts"), 171077, 653),
    (Item("chicken breasts", 1, "can", text="1 can chicken breasts"), 171110, 231),
    (Item("chicken tenderloins", 1, "pound", text="1 pound chicken tenderloins"), 171077, 544),
    (Item("graham cracker crust", 1, None, text="1 graham cracker crust"), 167520, 917),
    (Item("hot dogs", 8, None, text="8 hot dogs"), 2706166, 1414),
    (Item("ranch dressing", 1, "packet", text="1 packet ranch dressing"), 2680475, 78),
    (Item("ranch dressing", 0.5, "cup", text="1/2 cup ranch dressing"), 173592, 516),
    (Item("strawberry jam", 1, "jar", text="1 jar strawberry jam"), 169641, 1418),
    (Item("thick pork chops", 4, None, text="4 thick pork chops"), 168238, 1353),
    (Item("bacon", 0.5, "cup", text="1/2 cup cooked bacon"), 2705889, 187),
    (Item("chicken", 2, "cans", text="2 cans chicken, drained"), 171110, 462),
    (Item("v-8 juice", 2, "cups", text="2 cups V-8 juice"), 170063, 111),
    (Item("rice vinegar", 0.25, "cup", text="1/4 cup rice vinegar"), 172237, 11),
    (Item("hot water", 1, "cup", text="1 cup hot water"), 173647, 0),
    (Item("pork baby back ribs", 2, "pounds", text="2 pounds pork baby back ribs"), 168299, 2032),
    (Item("chex cereal", 2, "cups", text="2 cups Chex cereal"), 2776959, 225),
    (Item("seasoned rice vinegar", 0.25, "cup", text="1/4 cup seasoned rice vinegar"), 2567899, 100),
    (Item("sausage", 1, "lb", text="1 lb sausage"), 2706191, 1474),
    (Item("squash", 2, "cups", text="2 cups cooked squash"), 170488, 72),
])
def test_family_gap_lines(real_db, item, fdc_id, kcal):
    line = analyze([item], real_db, load_default_overrides()).lines[0]
    assert line.counted, line.reason
    assert line.fdc_id == fdc_id
    assert line.nutrients["energy_kcal"] == pytest.approx(kcal, abs=1)


def test_chicken_tenderloin_count_is_not_counted(real_db):
    # USDA has no weight for one tenderloin; the breast's piece would be far too heavy.
    item = Item("chicken tenderloins", 8, None, text="8 chicken tenderloins")
    line = analyze([item], real_db, load_default_overrides()).lines[0]
    assert not line.counted


@pytest.mark.parametrize("item, fdc_id, kcal", [
    (Item("bottom round beef roast", 3, "pounds", fdc_id=170631, text="3 lb bottom round beef roast"), 174058, 1905),
    (Item("top round roast", 2, "pounds", fdc_id=171756, text="2 lb top round roast"), 173983, 1161),
    (Item("yellow potatoes", 1, "pound", fdc_id=790646, text="1 lb yellow potatoes"), 2346403, 325),
    (Item("Yukon gold potatoes", 3, "medium", fdc_id=2346403, text="3 medium Yukon gold potatoes"), 2346403, 457),
    (Item("Worcestershire", 1, "tablespoon", text="1 tablespoon Worcestershire"), 2707447, 12),
    (Item("dried black-eyed peas", 1, "cup", fdc_id=2644284, text="1 cup dried black-eyed peas"), 173758, 561),
    (Item("black-eyed peas", 1, "cup", text="1 cup cooked black-eyed peas"), 173759, 198),
    (Item("skim milk", 1, "cup", fdc_id=2705401, text="1 cup skim milk"), 171269, 83),
    (Item("low-sodium beef broth", 1, "cup", fdc_id=171609, text="1 cup low-sodium beef broth"), 172889, 13),
    (Item("coleslaw", 1, "package", fdc_id=2709815, text="1 package coleslaw"), 169975, 99),
    (Item("coleslaw", 1, "cup", fdc_id=2709815, text="1 cup coleslaw"), 2709815, 257),
    (Item("coleslaw mix", 4, "cups", fdc_id=2709817, text="4 cups coleslaw mix"), 169975, 70),
    (Item("russet potatoes", 2, "cups", fdc_id=2346401, text="2 cups diced russet potatoes"), 2346401, 243),
    (Item("plain nonfat yogurt", 1, "cup", fdc_id=2647437, text="1 cup plain nonfat yogurt"), 2647437, 123),
    (Item("low-fat buttermilk", 1, "cup", fdc_id=2259792, text="1 cup low-fat buttermilk"), 2259792, 105),
    (Item("ground flaxseed", 2, "tablespoons", fdc_id=2262075, text="2 tablespoons ground flaxseed"), 2262075, 72),
    (Item("cashews", 2, "tablespoons", fdc_id=2515374, text="2 tablespoons cashews"), 2515374, 87),
    (Item("stevia sweetener", 1, "tablespoon", fdc_id=170679, text="1 tablespoon stevia sweetener"), 2710264, 0),
    (Item("corn cobs", 4, None, fdc_id=168544, text="4 corn cobs"), 169998, 351),
    (Item("corn", 4, "ears", fdc_id=2709783, text="4 ears corn"), 169998, 351),
    (Item("corn", 1, "can", fdc_id=2709783, text="1 can corn"), 169214, 289),
    (Item("black-eyed peas", 1, "can", per_item_quantity=15, per_item_unit="ounce",
          text="1 can (15 oz) black-eyed peas, drained"), 173759, 296),
])
def test_second_comparison_lines(real_db, item, fdc_id, kcal):
    line = analyze([item], real_db, load_default_overrides()).lines[0]
    assert line.counted, line.reason
    assert line.fdc_id == fdc_id
    assert line.nutrients["energy_kcal"] == pytest.approx(kcal, abs=1)
