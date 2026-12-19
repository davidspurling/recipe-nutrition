"""Build the local nutrition database from USDA FoodData Central CSV zips.

Reads the zips as downloaded from https://fdc.nal.usda.gov/download-datasets
(no unzipping needed) and keeps only foods of the data types in KEEP_TYPES,
with their nutrients and portion weights.

Usage:
    recipe-nutrition-import OUTPUT.sqlite ZIP [ZIP ...]

The database is written to a temporary file first and renamed at the end,
so a failed import never leaves a half-built database behind.
"""
import argparse
import csv
import io
import os
import sqlite3
import sys
import zipfile
from datetime import date

KEEP_TYPES = {"foundation_food", "sr_legacy_food", "survey_fndds_food"}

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


def import_zip(conn, zip_path):
    """Add one USDA zip to the database. Returns counts for the report."""
    source = os.path.basename(zip_path)
    counts = {"foods": 0, "nutrient_values": 0, "portions": 0, "portions_without_food": 0}
    with zipfile.ZipFile(zip_path) as archive:
        keep_ids = set()
        for row in open_member(archive, "food.csv"):
            if row["data_type"] not in KEEP_TYPES:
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
        if not keep_ids:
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


def build(output_path, zip_paths):
    """Build a new database at output_path from the given zips."""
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
            report[os.path.basename(zip_path)] = import_zip(conn, zip_path)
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


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the nutrition database from USDA FDC CSV zips.")
    parser.add_argument("output", help="database file to write, e.g. usda_data/fdc.sqlite")
    parser.add_argument("zips", nargs="+", help="USDA CSV zips (Foundation, SR Legacy, FNDDS)")
    args = parser.parse_args(argv)
    try:
        report = build(args.output, args.zips)
    except UsdaDataError as error:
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
