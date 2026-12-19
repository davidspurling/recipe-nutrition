"""The override table: hand-made fixes that beat the matcher.

A TOML file, one table per ingredient name (lowercase, as the recipe line
names it):

    [foods."flour"]
    fdc_id = 789890          # the food to use instead of the match
    portions_from = 169761   # take portion weights from this food instead
    grams = { cup = 125, count = 2 }   # grams in one unit; "count" = one item
    note = "why"             # for people; ignored by the code

Every key is optional except that an entry must set at least one of
fdc_id, portions_from or grams. Unknown keys are an error.

A second table gives portion weights by food, whatever the recipe calls
it. Many Foundation foods have none, so they borrow an SR Legacy food's:

    [portions]
    789828 = 173430   # Butter, stick, unsalted <- Butter, without salt
"""
import tomllib
from dataclasses import dataclass, field
from importlib import resources

from recipe_nutrition.units import normalize_unit

KNOWN_KEYS = {"fdc_id", "portions_from", "grams", "note"}
KNOWN_TABLES = {"foods", "portions"}


@dataclass
class Override:
    fdc_id: int | None = None
    portions_from: int | None = None
    grams: dict = field(default_factory=dict)
    note: str | None = None


@dataclass
class Overrides:
    """foods: {ingredient name: Override}; portions: {fdc_id: fdc_id}."""
    foods: dict = field(default_factory=dict)
    portions: dict = field(default_factory=dict)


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
        for key, value in data.get("portions", {}).items():
            if not key.isdigit() or not isinstance(value, int):
                raise OverrideError(f"{path}: portions: '{key} = {value}' must be two FDC IDs")
            result.portions[int(key)] = value
    return result


def load_default_overrides(*extra_paths):
    """The shipped table, then the caller's files on top."""
    return load_overrides(default_path(), *extra_paths)


def parse_entry(path, name, entry):
    unknown = set(entry) - KNOWN_KEYS
    if unknown:
        raise OverrideError(f"{path}: {name}: unknown keys {sorted(unknown)}")
    override = Override(
        fdc_id=entry.get("fdc_id"),
        portions_from=entry.get("portions_from"),
        note=entry.get("note"),
    )
    for unit, grams in entry.get("grams", {}).items():
        if not isinstance(grams, (int, float)) or grams <= 0:
            raise OverrideError(f"{path}: {name}: grams for '{unit}' must be a positive number")
        if unit == "count":
            override.grams["count"] = float(grams)
        else:
            override.grams[normalize_unit(unit)] = float(grams)
    if override.fdc_id is None and override.portions_from is None and not override.grams:
        raise OverrideError(f"{path}: {name}: set fdc_id, portions_from or grams")
    return override
