"""Build a small search index of USDA Branded Foods, for picking overrides.

Usage: python branded_index.py <branded zip> <out.sqlite>
Then: python branded_index.py --search <out.sqlite> word [word ...]

The index has each product's brand, name, serving, package weight and kcal
per 100 g, not its full nutrients: the nutrition database gets only the
products the override table names (recipe-nutrition-import does that).
"""
import os
import sqlite3
import sys
import zipfile

from recipe_nutrition.usda_import import empty_to_none, open_member, to_float

SCHEMA = """
CREATE TABLE product (
    fdc_id INTEGER PRIMARY KEY,
    description TEXT NOT NULL,
    brand_owner TEXT,
    brand_name TEXT,
    gtin_upc TEXT,
    serving_size REAL,
    serving_size_unit TEXT,
    household_serving TEXT,
    package_weight TEXT,
    category TEXT,
    available_date TEXT,
    discontinued_date TEXT,
    kcal_per_100g REAL
);
"""
ENERGY_IDS = ("1008", "2047", "2048")


def build(zip_path, out_path):
    temp_path = out_path + ".tmp"
    if os.path.exists(temp_path):
        os.remove(temp_path)
    conn = sqlite3.connect(temp_path)
    conn.executescript(SCHEMA)
    with zipfile.ZipFile(zip_path) as archive:
        for row in open_member(archive, "food.csv"):
            if row["data_type"] == "branded_food":
                conn.execute("INSERT INTO product (fdc_id, description) VALUES (?, ?)",
                             (int(row["fdc_id"]), row["description"]))
        for row in open_member(archive, "branded_food.csv"):
            conn.execute(
                "UPDATE product SET brand_owner = ?, brand_name = ?, gtin_upc = ?, serving_size = ?,"
                " serving_size_unit = ?, household_serving = ?, package_weight = ?, category = ?,"
                " available_date = ?, discontinued_date = ? WHERE fdc_id = ?",
                (empty_to_none(row["brand_owner"]), empty_to_none(row["brand_name"]),
                 empty_to_none(row["gtin_upc"]), to_float(row["serving_size"]),
                 empty_to_none(row["serving_size_unit"]), empty_to_none(row["household_serving_fulltext"]),
                 empty_to_none(row["package_weight"]), empty_to_none(row["branded_food_category"]),
                 empty_to_none(row["available_date"]), empty_to_none(row["discontinued_date"]),
                 int(row["fdc_id"])),
            )
        for row in open_member(archive, "food_nutrient.csv"):
            if row["nutrient_id"] not in ENERGY_IDS:
                continue
            amount = to_float(row["amount"])
            if amount is None:
                continue
            conn.execute("UPDATE product SET kcal_per_100g = coalesce(kcal_per_100g, ?) WHERE fdc_id = ?",
                         (amount, int(row["fdc_id"])))
    conn.commit()
    conn.close()
    os.replace(temp_path, out_path)


def search(index_path, words):
    conn = sqlite3.connect(index_path)
    text = "lower(coalesce(brand_owner, '') || ' ' || coalesce(brand_name, '') || ' ' || description)"
    where = " AND ".join(f"{text} LIKE ?" for _ in words)
    rows = conn.execute(
        f"SELECT fdc_id, brand_name, brand_owner, description, serving_size, serving_size_unit,"
        f" household_serving, package_weight, kcal_per_100g, available_date FROM product WHERE {where}"
        f" AND discontinued_date IS NULL ORDER BY available_date DESC LIMIT 25",
        [f"%{word.lower()}%" for word in words],
    )
    for row in rows:
        values = []
        for value in row:
            if value is None:
                value = ""
            elif isinstance(value, float):
                value = f"{value:g}"
            values.append(str(value)[:70])
        print(" | ".join(values))


def main():
    if sys.argv[1] == "--search":
        search(sys.argv[2], sys.argv[3:])
    else:
        build(sys.argv[1], sys.argv[2])
        print(f"wrote {sys.argv[2]}")


if __name__ == "__main__":
    main()
