# recipe-nutrition

Estimate recipe nutrition from ingredient lines with a local copy of USDA
FoodData Central. Work in progress.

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

## License

MIT
