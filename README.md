# recipe-nutrition

[![Tests](https://github.com/davidspurling/recipe-nutrition/actions/workflows/tests.yml/badge.svg)](https://github.com/davidspurling/recipe-nutrition/actions/workflows/tests.yml)

Estimate a recipe's nutrition from its ingredient lines, using a local copy
of USDA FoodData Central. It gives calories, protein, fat, saturated fat,
carbs, fiber, sugars, sodium and cholesterol, the USDA food and grams used
for each line, and the lines it could not count.

**Built with:** Python 3.11+, SQLite,
[ingredient-parser-nlp](https://pypi.org/project/ingredient-parser-nlp/),
pytest, ruff and GitHub Actions.

**In use:** written for
[family-recipes](https://github.com/davidspurling/family-recipes), a Flask
site for a family's recipe collection, whose recipe pages show an estimate
from it. The matching rules and the override table were tuned on that
site's real recipes (about 3,800 ingredient lines, 89% counted).

## Why this exists

Online nutrition analyzers send your recipe to a service, limit how many
you can run, or guess without saying so: of the ones we tried, some dropped
lines silently and some matched the wrong food. This package runs offline
against USDA's own data and shows its work, so a wrong match is easy to
spot and fix.

## What it does

- Reads each line with ingredient-parser-nlp, which also suggests a USDA
  food.
- Turns the amount into grams: by weight, by volume with the food's USDA
  portion weights, or by count ("2 large eggs", "1 (15 oz) can").
- Follows cooking rules a plain lookup misses. Chicken or rice by the cup
  is counted as cooked, by weight as raw. A drained can counts the drained
  weight. "1 lime, juiced" counts only the juice.
- An override table (`src/recipe_nutrition/data/overrides.toml`) fixes the
  parser's food choices and adds portion weights USDA lacks. Its header
  explains each table. Callers can load their own on top.
- Brand-name products (Bisquick, ranch dressing mix, Cajun seasoning,
  boxed rice and pudding mixes) come from USDA Branded Foods label data.
- Lines with no amount ("salt to taste") or no match are listed, not
  guessed.
- Foods USDA still lacks (a brand, a mix) can be typed in from their nutrition
  label (`recipe_nutrition.custom.from_label`), then counted by weight or
  by the label's serving.

It is an estimate, not a lab result: show the matches to whoever reads it.

## Install

```
pip install "recipe-nutrition[nlp] @ git+https://github.com/davidspurling/recipe-nutrition@v0.2.0"
```

The `nlp` extra brings the ingredient parser.

## Build the database

Download these CSV zips from https://fdc.nal.usda.gov/download-datasets
into `usda_data/`:

- Foundation Foods
- SR Legacy (April 2018)
- FNDDS 2021-2023 (Survey Foods, October 2024)
- Branded Foods (about 450 MB), for brand-name products such as seasoning
  blends and boxed mixes

Then:

```
recipe-nutrition-import usda_data/fdc.sqlite usda_data/*.zip
```

The Branded Foods zip has several hundred thousand products, so only the
ones the override table names are imported (`--overrides FILE` adds yours).
The database is about 42 MB. It is not part of the package: build it once
and point your app at the file.

`tools/branded_index.py` builds a small search index of the branded
products (brand, name, serving, package weight, kcal) for choosing them.

## Use it

```python
from recipe_nutrition.adapters.ingredient_parser_nlp import parse_line
from recipe_nutrition.calculate import analyze
from recipe_nutrition.foods import FoodDatabase
from recipe_nutrition.overrides import load_default_overrides

db = FoodDatabase("usda_data/fdc.sqlite")
items = []
for line in ["2 cups flour", "1 cup butter", "2 large eggs"]:
    item = parse_line(line)
    if item is not None:
        items.append(item)
result = analyze(items, db, load_default_overrides(), servings=24)

print(round(result.per_serving["energy_kcal"]))
for line in result.lines:
    print(line.item.text, "|", line.description, "|", line.grams, "|", line.reason)
```

## Run the tests

```
pip install -e ".[nlp,test]" ruff
ruff check .
pytest
```

The tests build a small database of their own, so they don't need the USDA
download.

## License

MIT. USDA FoodData Central data is in the public domain.
