"""Run the calculator over every recipe in a family-recipes database copy.

Usage: python coverage_report.py <recipe.db> <fdc.sqlite> <out.csv>
Skips recipes in SKIP_CATEGORIES (not food). Prints how many lines were
counted and the commonest reasons and names
for lines that were not. Writes one row per line to out.csv (real family
data: keep it in local_data/).
"""
import collections
import csv
import json
import sqlite3
import sys

from recipe_nutrition.adapters.ingredient_parser_nlp import parse_line
from recipe_nutrition.calculate import analyze
from recipe_nutrition.foods import FoodDatabase
from recipe_nutrition.overrides import load_default_overrides, missing_foods

# Recipe categories that are not food, compared case-insensitively.
SKIP_CATEGORIES = {"household stuff"}


def recipe_lines(recipe_db):
    conn = sqlite3.connect(recipe_db)
    for recipe_id, text in conn.execute("SELECT recipe_id, recipe_json FROM recipe_tbl"):
        recipe = json.loads(text)
        category = recipe.get("recipeCategory") or ""
        if category.strip().lower() in SKIP_CATEGORIES:
            continue
        lines = []
        for line in recipe.get("recipeIngredient") or []:
            line = line.strip()
            if line and not line.startswith("***"):
                lines.append(line)
        yield recipe_id, recipe.get("name", ""), lines
    conn.close()


def main():
    recipe_db, fdc_db, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    db = FoodDatabase(fdc_db)
    overrides = load_default_overrides()
    problems = missing_foods(overrides, db)
    if problems:
        for problem in problems:
            print(f"error: override table: {problem}", file=sys.stderr)
        sys.exit(1)
    reasons = collections.Counter()
    names_by_reason = collections.defaultdict(collections.Counter)
    total = 0
    counted = 0
    with open(out_path, "w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(["recipe_id", "recipe", "line", "name", "counted", "reason", "fdc_id",
                         "description", "grams", "how", "kcal", "notes"])
        for recipe_id, recipe_name, lines in recipe_lines(recipe_db):
            items = []
            for line in lines:
                item = parse_line(line)
                if item is not None:
                    items.append(item)
            result = analyze(items, db, overrides)
            for line in result.lines:
                total += 1
                kcal = line.nutrients.get("energy_kcal")
                if line.counted:
                    counted += 1
                else:
                    reasons[line.reason] += 1
                    names_by_reason[line.reason][line.item.name.lower()] += 1
                writer.writerow([
                    recipe_id, recipe_name, line.item.text, line.item.name, line.counted, line.reason,
                    line.fdc_id, line.description,
                    "" if line.grams is None else round(line.grams, 1), line.how,
                    "" if kcal is None else round(kcal), "; ".join(line.notes),
                ])
    db.close()

    print(f"{counted} of {total} lines counted ({counted / total:.0%})")
    for reason, count in reasons.most_common(15):
        top = ", ".join(f"{name} ({n})" for name, n in names_by_reason[reason].most_common(8))
        print(f"  {count:4} {reason}: {top}")


if __name__ == "__main__":
    main()
