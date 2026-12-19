"""The override table: hand-made fixes that beat the matcher.

A TOML file, one table per ingredient name (lowercase, as the recipe line
names it):

    [foods."flour"]
    fdc_id = 789890          # the food to use instead of the match
    volume_fdc_id = 168878   # the food when measured by volume (cups, spoons)
    portions_from = 169761   # take portion weights from this food instead
    grams = { cup = 125, count = 2 }   # grams in one unit; "count" = one item
    note = "why"             # for people; ignored by the code

Every key is optional except that an entry must set at least one of
fdc_id, portions_from or grams. Unknown keys are an error.

volume_fdc_id is for foods bought raw but measured cooked: "1 lb chicken"
is raw, "2 cups chicken" is cooked. A line that says "uncooked", "raw" or
"dry" always uses fdc_id; one that says "cooked" uses volume_fdc_id. The first such word wins.

A second table names a twin for a food, whatever the recipe calls it: a
very similar food whose portion weights are used, and whose nutrient
values fill any the food lacks. Many Foundation foods have no household
measures, no energy or no sodium, so they get an SR Legacy twin:

    [twins]
    789828 = 173430   # Butter, stick, unsalted <- Butter, without salt

A third table gives grams per unit by food, mostly standard container
sizes the USDA data lacks. A recipe's own size ("1 can (15 oz)") wins:

    [sizes]
    333281 = { can = 411 }   # Tomatoes, canned, diced: 14.5 oz can
"""
import tomllib
from dataclasses import dataclass, field
from importlib import resources

from recipe_nutrition.units import normalize_unit

KNOWN_KEYS = {"fdc_id", "volume_fdc_id", "portions_from", "grams", "note"}
KNOWN_TABLES = {"foods", "twins", "sizes"}


@dataclass
class Override:
    fdc_id: int | None = None
    volume_fdc_id: int | None = None
    portions_from: int | None = None
    grams: dict = field(default_factory=dict)
    note: str | None = None


@dataclass
class Overrides:
    """foods: {ingredient name: Override}; twins: {fdc_id: twin fdc_id};
    sizes: {fdc_id: {unit: grams in one}}."""
    foods: dict = field(default_factory=dict)
    twins: dict = field(default_factory=dict)
    sizes: dict = field(default_factory=dict)


class OverrideError(Exception):
    """The override file is not valid."""


def default_path():
    """The override table shipped with the package."""
    return resources.files("recipe_nutrition") / "data" / "overrides.toml"


def load_overrides(*paths):
    """Read override files into one Overrides. Later files win."""
    result = Overrides()
    for path in paths:
        with open(path, "rb") as file:
            data = tomllib.load(file)
        unknown = set(data) - KNOWN_TABLES
        if unknown:
            raise OverrideError(f"{path}: unknown tables {sorted(unknown)}")
        for name, entry in data.get("foods", {}).items():
            result.foods[name.strip().lower()] = parse_entry(path, name, entry)
        for key, value in data.get("twins", {}).items():
            if not key.isdigit() or not isinstance(value, int):
                raise OverrideError(f"{path}: twins: '{key} = {value}' must be two FDC IDs")
            result.twins[int(key)] = value
        for key, value in data.get("sizes", {}).items():
            if not key.isdigit() or not isinstance(value, dict):
                raise OverrideError(f"{path}: sizes: '{key}' must be an FDC ID with {{ unit = grams }}")
            result.sizes[int(key)] = parse_grams(path, f"sizes.{key}", value)
    return result


def missing_foods(overrides, db):
    """Return a message for every FDC ID in overrides that db lacks."""
    problems = []
    for name, entry in overrides.foods.items():
        for key in ("fdc_id", "volume_fdc_id", "portions_from"):
            fdc_id = getattr(entry, key)
            if fdc_id is not None and db.food(fdc_id) is None:
                problems.append(f"foods.{name}: {key} {fdc_id} is not in the database")
    for fdc_id, twin in overrides.twins.items():
        for value in (fdc_id, twin):
            if db.food(value) is None:
                problems.append(f"twins: {fdc_id} = {twin}: {value} is not in the database")
    for fdc_id in overrides.sizes:
        if db.food(fdc_id) is None:
            problems.append(f"sizes: {fdc_id} is not in the database")
    return problems


def load_default_overrides(*extra_paths):
    """The shipped table, then the caller's files on top."""
    return load_overrides(default_path(), *extra_paths)


def parse_entry(path, name, entry):
    unknown = set(entry) - KNOWN_KEYS
    if unknown:
        raise OverrideError(f"{path}: {name}: unknown keys {sorted(unknown)}")
    override = Override(
        fdc_id=entry.get("fdc_id"),
        volume_fdc_id=entry.get("volume_fdc_id"),
        portions_from=entry.get("portions_from"),
        note=entry.get("note"),
        grams=parse_grams(path, name, entry.get("grams", {})),
    )
    if override.fdc_id is None and override.portions_from is None and not override.grams:
        raise OverrideError(f"{path}: {name}: set fdc_id, portions_from or grams")
    if override.volume_fdc_id is not None and override.fdc_id is None:
        raise OverrideError(f"{path}: {name}: volume_fdc_id needs fdc_id for weights and counts")
    return override


def parse_grams(path, name, table):
    """{unit: grams in one} with standard unit names; "count" = one item."""
    result = {}
    for unit, grams in table.items():
        if not isinstance(grams, (int, float)) or grams <= 0:
            raise OverrideError(f"{path}: {name}: grams for '{unit}' must be a positive number")
        if unit == "count":
            result["count"] = float(grams)
        else:
            result[normalize_unit(unit)] = float(grams)
    return result
