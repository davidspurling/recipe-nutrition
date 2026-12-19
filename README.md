# recipe-nutrition

Estimate recipe nutrition from ingredient lines with a local copy of USDA
FoodData Central. Gives calories, protein, fat, saturated fat, carbs, fiber,
sugars, sodium and cholesterol for a recipe, with each line's match and the
lines it could not count. It is an estimate: check the matches.

## Install

```
pip install ".[nlp]"
```

The `nlp` extra brings the ingredient parser (ingredient-parser-nlp), which
reads the lines and suggests a USDA food for each. Python 3.11 or newer.

## Build the database

Download these CSV zips from https://fdc.nal.usda.gov/download-datasets
into `usda_data/`:

- Foundation Foods
- SR Legacy (April 2018)
- FNDDS 2021-2023 (Survey Foods, October 2024)

Then:

```
pip install -e .
recipe-nutrition-import usda_data/fdc.sqlite usda_data/*.zip
```

The database is about 42 MB. It is not part of the package: build it once
and point the app at the file.

## Override table

`src/recipe_nutrition/data/overrides.toml` fixes the parser's food choices
and adds portion weights USDA lacks. Its header explains each table. Pass
your own on top with `load_default_overrides("mine.toml")` and
`Estimator(path, overrides=...)`.

## License

MIT
