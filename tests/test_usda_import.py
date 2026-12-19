import sqlite3
import zipfile

import pytest

from recipe_nutrition.usda_import import UsdaDataError, build, package_grams, serving_text

FOOD = """fdc_id,data_type,description,food_category_id,publication_date
100,sr_legacy_food,"Beef, ground, 80% lean meat / 20% fat, raw",13,2019-04-01
101,sr_legacy_food,"Salt, table",2,2019-04-01
102,sub_sample_food,"Beef, sample 3",13,2019-04-01
"""
NUTRIENT = """id,name,unit_name,nutrient_nbr,rank
1008,Energy,KCAL,208,300
1003,Protein,G,203,600
"""
FOOD_NUTRIENT = """id,fdc_id,nutrient_id,amount,data_points,derivation_id
1,100,1008,254,,
2,100,1003,17.17,,
3,101,1008,0,,
4,101,1003,,,
5,102,1008,999,,
"""
MEASURE_UNIT = """id,name
1000,cup
9999,undetermined
"""
FOOD_PORTION = """id,fdc_id,seq_num,amount,measure_unit_id,portion_description,modifier,gram_weight
1,100,1,4.0,9999,,oz,113.4
2,101,1,1.0,1000,,,292
3,101,2,1.0,9999,,tsp,
4,102,1,1.0,1000,,,1
5,,1,1.0,,,,30.0
"""


def make_zip(path, folder="FoodData_Central_sr_legacy_food_csv_2018-04", food_nutrient=FOOD_NUTRIENT):
    files = {
        "food.csv": FOOD,
        "nutrient.csv": NUTRIENT,
        "food_nutrient.csv": food_nutrient,
        "measure_unit.csv": MEASURE_UNIT,
        "food_portion.csv": FOOD_PORTION,
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in files.items():
            archive.writestr(f"{folder}/{name}", text)
    return str(path)


def test_build_keeps_wanted_foods_nutrients_and_portions(tmp_path):
    zip_path = make_zip(tmp_path / "sr.zip")
    db_path = str(tmp_path / "fdc.sqlite")

    report = build(db_path, [zip_path])

    assert report["sr.zip"] == {"foods": 2, "nutrient_values": 3, "portions": 2, "portions_without_food": 1}
    conn = sqlite3.connect(db_path)
    foods = conn.execute("SELECT fdc_id FROM food ORDER BY fdc_id").fetchall()
    assert foods == [(100,), (101,)]
    kcal = conn.execute("SELECT amount FROM food_nutrient WHERE fdc_id = 100 AND nutrient_id = 1008").fetchone()
    assert kcal == (254.0,)
    portion = conn.execute("SELECT amount, unit, modifier, gram_weight FROM portion WHERE fdc_id = 100").fetchone()
    assert portion == (4.0, "undetermined", "oz", 113.4)
    cup = conn.execute("SELECT unit, gram_weight FROM portion WHERE fdc_id = 101").fetchone()
    assert cup == ("cup", 292.0)
    sources = conn.execute("SELECT value FROM meta WHERE key = 'sources'").fetchone()
    assert sources == ("sr.zip",)
    conn.close()


def test_nutrient_numbers_are_mapped_to_ids(tmp_path):
    # FNDDS 2021-2023 puts the old nutrient number (208) in nutrient_id.
    fndds_style = FOOD_NUTRIENT.replace(",1008,", ",208,").replace(",1003,", ",203,")
    zip_path = make_zip(tmp_path / "fndds.zip", food_nutrient=fndds_style)
    db_path = str(tmp_path / "fdc.sqlite")

    build(db_path, [zip_path])

    conn = sqlite3.connect(db_path)
    rows = conn.execute("SELECT nutrient_id, amount FROM food_nutrient WHERE fdc_id = 100 ORDER BY 1").fetchall()
    assert rows == [(1003, 17.17), (1008, 254.0)]
    conn.close()


def test_unknown_nutrient_fails(tmp_path):
    unknown = FOOD_NUTRIENT.replace(",1008,254", ",4242,254")
    zip_path = make_zip(tmp_path / "bad.zip", food_nutrient=unknown)

    with pytest.raises(UsdaDataError, match="nutrient 4242 is not in nutrient.csv"):
        build(str(tmp_path / "fdc.sqlite"), [zip_path])


def test_same_food_in_two_zips_fails_and_leaves_no_file(tmp_path):
    first = make_zip(tmp_path / "a.zip")
    second = make_zip(tmp_path / "b.zip")
    db_path = tmp_path / "fdc.sqlite"

    with pytest.raises(UsdaDataError, match="already in the database"):
        build(str(db_path), [first, second])

    assert not db_path.exists()
    assert not (tmp_path / "fdc.sqlite.tmp").exists()


def test_missing_csv_fails(tmp_path):
    zip_path = tmp_path / "bad.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("x/food.csv", FOOD)

    with pytest.raises(UsdaDataError, match="nutrient.csv"):
        build(str(tmp_path / "fdc.sqlite"), [str(zip_path)])


def test_missing_zip_fails(tmp_path):
    with pytest.raises(UsdaDataError, match="not found"):
        build(str(tmp_path / "fdc.sqlite"), [str(tmp_path / "nope.zip")])


BRANDED_FOOD = """fdc_id,data_type,description,food_category_id,publication_date
500,branded_food,RANCH SEASONING MIX,,2024-01-01
501,branded_food,OTHER PRODUCT,,2024-01-01
"""
BRANDED_DETAILS = (
    "fdc_id,brand_owner,brand_name,subbrand_name,gtin_upc,ingredients,not_a_significant_source_of,"
    "serving_size,serving_size_unit,household_serving_fulltext,branded_food_category,data_source,"
    "package_weight\n"
    "500,Big Food Co,Hidden Hill,,1,,,2.0,g,1 tsp,Seasoning,GDSN,1 oz/28 g\n"
    "501,Big Food Co,,,2,,,15.0,ml,1 Tbsp (15 ml),Oils,GDSN,\n"
)
BRANDED_NUTRIENT = """id,fdc_id,nutrient_id,amount,data_points,derivation_id
1,500,1008,300,,
2,501,1008,800,,
"""


def make_branded_zip(path):
    files = {
        "food.csv": BRANDED_FOOD,
        "branded_food.csv": BRANDED_DETAILS,
        "nutrient.csv": NUTRIENT,
        "food_nutrient.csv": BRANDED_NUTRIENT,
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in files.items():
            archive.writestr(f"FoodData_Central_branded_food_csv_2026-10-29/{name}", text)
    return str(path)


def test_branded_keeps_only_listed_products(tmp_path):
    db_path = str(tmp_path / "fdc.sqlite")
    report = build(db_path, [make_zip(tmp_path / "sr.zip"), make_branded_zip(tmp_path / "b.zip")],
                   branded_ids={100, 500})

    assert report["b.zip"]["foods"] == 1
    conn = sqlite3.connect(db_path)
    assert conn.execute("SELECT description FROM food WHERE fdc_id = 500").fetchone() == (
        "HIDDEN HILL: RANCH SEASONING MIX",)
    assert conn.execute("SELECT count(*) FROM food WHERE fdc_id = 501").fetchone() == (0,)
    portions = conn.execute(
        "SELECT amount, unit, description, gram_weight FROM portion WHERE fdc_id = 500 ORDER BY rowid").fetchall()
    assert portions == [(None, None, "1 tsp", 2.0), (1.0, "package", None, 28.0)]
    assert conn.execute("SELECT amount FROM food_nutrient WHERE fdc_id = 500").fetchone() == (300,)


def test_branded_product_not_found_fails(tmp_path):
    with pytest.raises(UsdaDataError, match="999"):
        build(str(tmp_path / "fdc.sqlite"), [make_branded_zip(tmp_path / "b.zip")], branded_ids={500, 999})


def test_branded_zip_needs_listed_products(tmp_path):
    with pytest.raises(UsdaDataError, match="names no products"):
        build(str(tmp_path / "fdc.sqlite"), [make_branded_zip(tmp_path / "b.zip")])


@pytest.mark.parametrize("text, grams", [
    ("1 oz/28 g", 28), ("8 ONZ", 8 * 28.3495), ("340 GRM", 340), ("30 LBR", 30 * 453.592),
    ("16 oz/1 lbs/453 g", 453), ("12 oz", 12 * 28.3495), ("20 fl oz/1.25 PT/591 mL", None), ("", None), ("1 1N", None),
])
def test_package_grams(text, grams):
    if grams is None:
        assert package_grams(text) is None
    else:
        assert package_grams(text) == pytest.approx(grams)


@pytest.mark.parametrize("text, expected", [
    ("1 Tbsp (8 g)", "1 tbsp (8 g)"), ("1/4 tsp.", "1/4 tsp."), ("1 1/2 cup (39g)", "1.5 cup (39g)"),
    ("51", None), ("2.0 ONZ", "2.0 onz"), ("", None), ("Cinnamon Chex", None),
])
def test_serving_text(text, expected):
    assert serving_text(text) == expected
