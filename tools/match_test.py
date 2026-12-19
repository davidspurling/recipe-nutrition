"""Run ingredient-parser foundation-foods matching over every ingredient line.

Usage: python match_test.py <recipe.db> <out.csv>
"""
import csv
import json
import sqlite3
import sys

from ingredient_parser import parse_ingredient


def ingredient_lines(db_path):
    conn = sqlite3.connect(db_path)
    rows = conn.execute("select recipe_id, recipe_json from recipe_tbl")
    for recipe_id, text in rows:
        recipe = json.loads(text)
        for line in recipe.get("recipeIngredient") or []:
            line = line.strip()
            if not line:
                continue
            if line.startswith("***"):
                continue
            yield recipe_id, recipe.get("name", ""), line


def main():
    db_path, out_path = sys.argv[1], sys.argv[2]
    with open(out_path, "w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(["recipe_id", "recipe", "line", "names", "amounts",
                         "fdc_ids", "fdc_texts", "fdc_types", "confidences"])
        count = 0
        for recipe_id, recipe_name, line in ingredient_lines(db_path):
            parsed = parse_ingredient(line, foundation_foods=True)
            names = " | ".join(n.text for n in parsed.name)
            amounts = " | ".join(str(a) for a in parsed.amount)
            foods = parsed.foundation_foods
            writer.writerow([
                recipe_id, recipe_name, line, names, amounts,
                " | ".join(str(f.fdc_id) for f in foods),
                " | ".join(f.text for f in foods),
                " | ".join(str(f.data_type) for f in foods),
                " | ".join(f"{f.confidence:.2f}" for f in foods),
            ])
            count += 1
            if count % 500 == 0:
                print(count, "lines", flush=True)
    print("done:", count, "lines")


if __name__ == "__main__":
    main()
