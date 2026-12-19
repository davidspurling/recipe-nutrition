"""Check that every FDC ID ingredient-parser can return is in the database.

Usage: python check_parser_ids.py <fdc.sqlite>
Needs ingredient-parser-nlp installed (the nlp extra).
"""
import collections
import csv
import gzip
import sqlite3
import sys
from importlib import resources


def parser_foods():
    data = resources.files("ingredient_parser") / "en" / "data" / "fdc_ingredients.csv.gz"
    with data.open("rb") as raw:
        with gzip.open(raw, "rt", encoding="utf-8") as text:
            return list(csv.DictReader(text))


def main():
    conn = sqlite3.connect(sys.argv[1])
    have = set(row[0] for row in conn.execute("SELECT fdc_id FROM food"))
    foods = parser_foods()
    missing = [food for food in foods if int(food["fdc_id"]) not in have]
    total = collections.Counter(food["data_type"] for food in foods)
    lost = collections.Counter(food["data_type"] for food in missing)
    for data_type in sorted(total):
        print(f"{data_type}: {total[data_type]} in parser, {lost[data_type]} missing")
    for food in missing[:40]:
        print(f"  {food['fdc_id']} {food['data_type']} {food['description']}")
    if missing:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
