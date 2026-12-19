"""Build the local nutrition database from USDA FoodData Central CSV zips.

Reads the zips as downloaded from https://fdc.nal.usda.gov/download-datasets
(no unzipping needed) and keeps only foods of the data types in KEEP_TYPES,
with their nutrients and portion weights.

The Branded Foods zip has several hundred thousand products, so from it only
the products the override table names are kept (as "BRAND: product name"),
with portions made from their label serving and package weight.

Usage:
    recipe-nutrition-import OUTPUT.sqlite ZIP [ZIP ...] [--overrides FILE ...]

The database is written to a temporary file first and renamed at the end,
so a failed import never leaves a half-built database behind.
"""
import argparse
import csv
import io
import os
import re
import sqlite3
import sys
import zipfile
from datetime import date

from recipe_nutrition.overrides import OverrideError, all_fdc_ids, load_default_overrides

KEEP_TYPES = {"foundation_food", "sr_legacy_food", "survey_fndds_food"}
BRANDED_TYPE = "branded_food"
BRANDED_FILE = "branded_food.csv"
# Package weights: "16 oz/454 g", "8 ONZ", "340 GRM", "30 LBR". Fluid
# ounces and liters are volumes, not weights, and are skipped.
PACKAGE_WEIGHT = re.compile(r"(\d+(?:\.\d+)?)\s*(g|grm|kg|kgm|oz|onz|lb|lbs|lbr)\b", re.IGNORECASE)
GRAMS_PER_UNIT = {"g": 1.0, "grm": 1.0, "kg": 1000.0, "kgm": 1000.0, "oz": 28.3495, "onz": 28.3495,
                  "lb": 453.592, "lbs": 453.592, "lbr": 453.592}
# "1 1/2 cup": a whole number and a fraction.
MIXED_NUMBER = re.compile(r"^(\d+)\s+(\d+)/(\d+)\s+(.*)$")

SCHEMA = """
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE food (
    fdc_id INTEGER PRIMARY KEY,
    data_type TEXT NOT NULL,
    description TEXT NOT NULL,
    source TEXT NOT NULL
);
CREATE TABLE nutrient (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    unit TEXT NOT NULL
);
-- amount is per 100 g of the food.
CREATE TABLE food_nutrient (
    fdc_id INTEGER NOT NULL REFERENCES food (fdc_id),
    nutrient_id INTEGER NOT NULL REFERENCES nutrient (id),
    amount REAL NOT NULL,
    PRIMARY KEY (fdc_id, nutrient_id)
);
-- One household measure, e.g. amount 1, unit "cup", modifier "chopped".
-- SR Legacy puts the unit text in modifier and unit is "undetermined";
-- FNDDS puts it in description ("1 cup").
CREATE TABLE portion (
    fdc_id INTEGER NOT NULL REFERENCES food (fdc_id),
    amount REAL,
    unit TEXT,
    description TEXT,
    modifier TEXT,
    gram_weight REAL NOT NULL
);
CREATE INDEX portion_fdc_id ON portion (fdc_id);
"""


class UsdaDataError(Exception):
    """The input files are not what the import expects."""


def open_member(archive, file_name):
    """Open one CSV inside a USDA zip, wherever its folder is."""
    matches = []
    for name in archive.namelist():
        if name == file_name or name.endswith("/" + file_name):
            matches.append(name)
    if len(matches) != 1:
        raise UsdaDataError(f"{archive.filename}: expected one {file_name}, found {len(matches)}")
    raw = archive.open(matches[0])
    return csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))


def to_float(text):
    """USDA CSVs leave missing numbers empty."""
    if text is None:
        return None
    text = text.strip()
    if text == "":
        return None
    return float(text)


def empty_to_none(text):
    if text is None:
        return None
    text = text.strip()
    if text == "":
        return None
    return text


def nutrient_id_for(value, nutrient_ids, id_by_number, source):
    """Turn food_nutrient's nutrient_id column into a nutrient ID.

    Most zips use the nutrient ID (1008 = Energy). FNDDS 2021-2023 uses the
    old nutrient number instead (208 = Energy), which nutrient.csv maps.
    """
    is_id = value in nutrient_ids
    is_number = value in id_by_number
    if is_id and is_number:
        raise UsdaDataError(f"{source}: nutrient {value} is both an ID and a nutrient number")
    if is_id:
        return value
    if is_number:
        return id_by_number[value]
    raise UsdaDataError(f"{source}: nutrient {value} is not in nutrient.csv")


def has_member(archive, file_name):
    for name in archive.namelist():
        if name == file_name or name.endswith("/" + file_name):
            return True
    return False


def wanted(row, branded, branded_ids):
    """Keep this food.csv row? From a branded zip, only the listed products."""
    if branded:
        return row["data_type"] == BRANDED_TYPE and int(row["fdc_id"]) in branded_ids
    return row["data_type"] in KEEP_TYPES


def import_zip(conn, zip_path, branded_ids=frozenset()):
    """Add one USDA zip to the database. Returns counts for the report.

    branded_ids: the Branded Foods products to keep from a branded zip.
    """
    source = os.path.basename(zip_path)
    counts = {"foods": 0, "nutrient_values": 0, "portions": 0, "portions_without_food": 0}
    with zipfile.ZipFile(zip_path) as archive:
        branded = has_member(archive, BRANDED_FILE)
        if branded and not branded_ids:
            raise UsdaDataError(f"{source}: a Branded Foods zip, but the override table names no products")
        keep_ids = set()
        for row in open_member(archive, "food.csv"):
            if not wanted(row, branded, branded_ids):
                continue
            fdc_id = int(row["fdc_id"])
            try:
                conn.execute(
                    "INSERT INTO food (fdc_id, data_type, description, source) VALUES (?, ?, ?, ?)",
                    (fdc_id, row["data_type"], row["description"], source),
                )
            except sqlite3.IntegrityError:
                raise UsdaDataError(f"{source}: food {fdc_id} is already in the database from another zip")
            keep_ids.add(fdc_id)
            counts["foods"] += 1
        if not keep_ids and not branded:
            raise UsdaDataError(f"{source}: no foods of types {sorted(KEEP_TYPES)}")

        nutrient_ids = set()
        id_by_number = {}
        for row in open_member(archive, "nutrient.csv"):
            nutrient_id = int(row["id"])
            nutrient_ids.add(nutrient_id)
            number = to_float(row.get("nutrient_nbr"))
            if number is not None:
                id_by_number[int(number)] = nutrient_id
            conn.execute(
                "INSERT OR IGNORE INTO nutrient (id, name, unit) VALUES (?, ?, ?)",
                (nutrient_id, row["name"], row["unit_name"]),
            )

        for row in open_member(archive, "food_nutrient.csv"):
            fdc_id = int(row["fdc_id"])
            if fdc_id not in keep_ids:
                continue
            amount = to_float(row["amount"])
            if amount is None:
                continue
            nutrient_id = nutrient_id_for(int(row["nutrient_id"]), nutrient_ids, id_by_number, source)
            conn.execute(
                "INSERT INTO food_nutrient (fdc_id, nutrient_id, amount) VALUES (?, ?, ?)",
                (fdc_id, nutrient_id, amount),
            )
            counts["nutrient_values"] += 1

        if branded:
            counts["portions"] = import_branded_details(conn, archive, keep_ids)
            return counts

        unit_names = {}
        for row in open_member(archive, "measure_unit.csv"):
            unit_names[row["id"]] = row["name"]

        for row in open_member(archive, "food_portion.csv"):
            # Foundation 2026-10 has portion rows with no food at all.
            if empty_to_none(row["fdc_id"]) is None:
                counts["portions_without_food"] += 1
                continue
            fdc_id = int(row["fdc_id"])
            if fdc_id not in keep_ids:
                continue
            gram_weight = to_float(row["gram_weight"])
            if gram_weight is None:
                continue
            conn.execute(
                "INSERT INTO portion (fdc_id, amount, unit, description, modifier, gram_weight)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    fdc_id,
                    to_float(row.get("amount")),
                    unit_names.get(row.get("measure_unit_id")),
                    empty_to_none(row.get("portion_description")),
                    empty_to_none(row.get("modifier")),
                    gram_weight,
                ),
            )
            counts["portions"] += 1
    return counts


def import_branded_details(conn, archive, keep_ids):
    """Add brand names and label portions for kept products. Returns portion count."""
    portions = 0
    for row in open_member(archive, BRANDED_FILE):
        fdc_id = int(row["fdc_id"])
        if fdc_id not in keep_ids:
            continue
        brand = empty_to_none(row["brand_name"]) or empty_to_none(row["brand_owner"])
        if brand is not None:
            conn.execute("UPDATE food SET description = ? || ': ' || description WHERE fdc_id = ?",
                         (brand.upper(), fdc_id))
        for portion in branded_portions(row):
            conn.execute(
                "INSERT INTO portion (fdc_id, amount, unit, description, modifier, gram_weight)"
                " VALUES (?, ?, ?, ?, NULL, ?)",
                (fdc_id, portion[0], portion[1], portion[2], portion[3]),
            )
            portions += 1
    return portions


def branded_portions(row):
    """(amount, unit, description, grams) rows from a branded_food.csv row.

    The label serving, when it is in grams and starts with a number
    ("1 Tbsp (8 g)", "1/4 cup", "1 1/2 cup"), and the package weight.
    """
    result = []
    grams = to_float(row["serving_size"])
    unit = (row["serving_size_unit"] or "").strip().lower()
    household = serving_text(row["household_serving_fulltext"])
    if grams and unit in ("g", "grm") and household is not None:
        result.append((None, None, household, grams))
    package = package_grams(row["package_weight"])
    if package is not None:
        result.append((1.0, "package", None, package))
    return result


def serving_text(text):
    """The household serving as "number words", or None if it isn't one."""
    text = empty_to_none(text)
    if text is None:
        return None
    text = text.lower()
    match = MIXED_NUMBER.match(text)
    if match is not None:
        whole, top, bottom, rest = match.groups()
        if int(bottom) == 0:
            return None
        text = f"{int(whole) + int(top) / int(bottom):g} {rest}"
    parts = text.split(None, 1)
    if len(parts) != 2 or not parts[0][:1].isdigit() or not parts[1][:1].isalpha():
        return None
    return text


def package_grams(text):
    """Grams in the package, or None. A weight given in grams wins over
    ounces or pounds ("1 oz/28 g" is 28 g)."""
    text = empty_to_none(text)
    if text is None:
        return None
    first = None
    for match in PACKAGE_WEIGHT.finditer(text):
        before = text[:match.start()].rstrip().lower()
        after = text[match.end():].lstrip().lower()
        if before.endswith("fl") or after.startswith("fl"):
            continue
        unit = match.group(2).lower()
        grams = float(match.group(1)) * GRAMS_PER_UNIT[unit]
        if unit in ("g", "grm"):
            return grams
        if first is None:
            first = grams
    return first


def build(output_path, zip_paths, branded_ids=frozenset()):
    """Build a new database at output_path from the given zips.

    branded_ids: the products to keep from a Branded Foods zip; every one
    must be found.
    """
    if not zip_paths:
        raise UsdaDataError("no zips given")
    for zip_path in zip_paths:
        if not os.path.isfile(zip_path):
            raise UsdaDataError(f"not found: {zip_path}")

    temp_path = output_path + ".tmp"
    if os.path.exists(temp_path):
        os.remove(temp_path)
    conn = sqlite3.connect(temp_path)
    report = {}
    try:
        conn.executescript(SCHEMA)
        for zip_path in zip_paths:
            report[os.path.basename(zip_path)] = import_zip(conn, zip_path, branded_ids)
        if branded_ids and any(has_branded_zip(path) for path in zip_paths):
            found = {row[0] for row in conn.execute("SELECT fdc_id FROM food")}
            missing = sorted(set(branded_ids) - found)
            if missing:
                raise UsdaDataError(f"override table names foods no zip has: {missing}")
        sources = ", ".join(os.path.basename(p) for p in zip_paths)
        conn.execute("INSERT INTO meta (key, value) VALUES ('sources', ?)", (sources,))
        conn.execute("INSERT INTO meta (key, value) VALUES ('built', ?)", (date.today().isoformat(),))
        conn.commit()
    except BaseException:
        conn.close()
        os.remove(temp_path)
        raise
    conn.close()
    os.replace(temp_path, output_path)
    return report


def has_branded_zip(zip_path):
    with zipfile.ZipFile(zip_path) as archive:
        return has_member(archive, BRANDED_FILE)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the nutrition database from USDA FDC CSV zips.")
    parser.add_argument("output", help="database file to write, e.g. usda_data/fdc.sqlite")
    parser.add_argument("zips", nargs="+", help="USDA CSV zips (Foundation, SR Legacy, FNDDS, Branded Foods)")
    parser.add_argument("--overrides", nargs="*", default=[],
                        help="your override files, on top of the shipped one: their branded products are kept too")
    args = parser.parse_args(argv)
    try:
        branded_ids = all_fdc_ids(load_default_overrides(*args.overrides))
        report = build(args.output, args.zips, branded_ids)
    except (UsdaDataError, OverrideError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    for source, counts in report.items():
        print(f"{source}: {counts['foods']} foods, {counts['nutrient_values']} nutrient values, "
              f"{counts['portions']} portions")
        if counts["portions_without_food"]:
            print(f"  skipped {counts['portions_without_food']} portion rows with no food ID")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
