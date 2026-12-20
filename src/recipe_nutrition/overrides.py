"""The override table: hand-made fixes that beat the matcher.

A TOML file, one table per ingredient name (lowercase, as the recipe line
names it):

    [foods."flour"]
    fdc_id = 789890          # the food to use instead of the match
    volume_fdc_id = 168878   # the food when measured by volume (cups, spoons)
    cooked_fdc_id = 169737   # the food only when the line says "cooked"
    if_line_has = { "95%" = 171790 }   # the food when the line has this text
    portions_from = 169761   # take portion weights from this food instead
    grams = { cup = 125, count = 2 }   # grams in one unit; "count" = one item
    note = "why"             # for people; ignored by the code

Every key is optional except that an entry must set at least one of
fdc_id, portions_from or grams. Unknown keys are an error.

volume_fdc_id is for foods bought raw but measured cooked: "1 lb chicken"
is raw, "2 cups chicken" is cooked. A line that says "uncooked", "raw" or
"dry" always uses fdc_id; one that says "cooked" uses volume_fdc_id. The first such word wins.

cooked_fdc_id is for foods measured dry even by volume ("2 cups elbow
macaroni"): only a line whose first such word is "cooked" uses it. An
entry sets volume_fdc_id or cooked_fdc_id, not both.

if_line_has picks the food from text anywhere in the line, case ignored:
"1 lb ground beef (93% lean)" or "extra-lean ground beef". The text found
first in the line wins. It replaces fdc_id; volume_fdc_id and
cooked_fdc_id still apply on top. It needs fdc_id for lines without it.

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

A fourth table names the parts of a whole food, by the word a line uses
for them. "zest of 1 lemon" or "1 lime, juiced" counts only that part:
its own food, and its grams per whole item:

    [parts.2709168]   # Lemon, raw
    zest = { fdc_id = 167749, grams = 6 }    # Lemon peel, raw
    juice = { fdc_id = 167747, grams = 48 }  # Lemon juice, raw

A fifth table holds custom foods typed in from a nutrition label (see
custom.py), with the label's values per serving. A name points to one
with custom instead of fdc_id:

    [custom."Whipped topping, store brand"]
    serving_grams = 9
    serving = "2 tbsp"
    calories = 25
    fat_g = 1.5             # also saturated_fat_g, carbs_g, fiber_g,
    sugars_g = 2            # protein_g, sodium_mg, cholesterol_mg

    [foods."cool whip"]
    custom = "Whipped topping, store brand"
"""
import tomllib
from dataclasses import dataclass, field
from importlib import resources

from recipe_nutrition.custom import CustomFoodError, from_label
from recipe_nutrition.units import normalize_unit

KNOWN_KEYS = {"fdc_id", "volume_fdc_id", "cooked_fdc_id", "if_line_has", "portions_from", "grams", "note", "custom"}
KNOWN_TABLES = {"foods", "twins", "sizes", "parts", "custom"}
# A part's name and the words in a line that ask for it.
PART_WORDS = {"zest": {"zest", "zested", "peel", "rind"}, "juice": {"juice", "juiced"}}


@dataclass
class Override:
    fdc_id: int | None = None
    volume_fdc_id: int | None = None
    cooked_fdc_id: int | None = None
    if_line_has: dict = field(default_factory=dict)   # {lowercase text: fdc_id}
    portions_from: int | None = None
    grams: dict = field(default_factory=dict)
    note: str | None = None
    custom: str | None = None    # a custom food's name, instead of fdc_id


@dataclass
class Part:
    """One part of a whole food: its own food and grams per whole item."""
    fdc_id: int
    grams: float


@dataclass
class Overrides:
    """foods: {ingredient name: Override}; twins: {fdc_id: twin fdc_id};
    sizes: {fdc_id: {unit: grams in one}}; parts: {fdc_id: {part name: Part}};
    custom: {custom food name, lowercase: CustomFood}."""
    foods: dict = field(default_factory=dict)
    twins: dict = field(default_factory=dict)
    sizes: dict = field(default_factory=dict)
    parts: dict = field(default_factory=dict)
    custom: dict = field(default_factory=dict)

    def set_food(self, name, fdc_id):
        """Count every line naming this ingredient as this food.

        For fixes kept somewhere other than a TOML file (a website's own
        table): replaces any entry for the name, file ones included.
        """
        name = name.strip(" .").lower()
        if not name:
            raise OverrideError("set_food: the ingredient name is empty")
        if not isinstance(fdc_id, int):
            raise OverrideError(f"set_food: {name}: fdc_id must be an FDC ID")
        self.foods[name] = Override(fdc_id=fdc_id)

    def set_size(self, fdc_id, unit, grams):
        """Grams in one unit of this food ("can", "count" = one item), on top
        of any sizes it has."""
        if not isinstance(fdc_id, int):
            raise OverrideError("set_size: fdc_id must be an FDC ID")
        table = parse_grams("set_size", str(fdc_id), {unit: grams})
        self.sizes.setdefault(fdc_id, {}).update(table)

    def set_custom_food(self, name, food):
        """Count every line naming this ingredient as this custom food
        (a CustomFood from custom.from_label).

        Like set_food, it replaces any entry for the name. The food is
        kept by its own name, so several names can share it.
        """
        name = name.strip(" .").lower()
        if not name:
            raise OverrideError("set_custom_food: the ingredient name is empty")
        if not hasattr(food, "per_100g"):
            raise OverrideError(f"set_custom_food: {name}: food must be a CustomFood")
        key = food.name.lower()
        self.custom[key] = food
        self.foods[name] = Override(custom=key)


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
        for key, value in data.get("parts", {}).items():
            if not key.isdigit() or not isinstance(value, dict):
                raise OverrideError(f"{path}: parts: '{key}' must be an FDC ID with part tables")
            result.parts[int(key)] = parse_parts(path, key, value)
        for key, value in data.get("custom", {}).items():
            result.custom[key.strip().lower()] = parse_custom(path, key, value)
    for name, entry in result.foods.items():
        if entry.custom is not None and entry.custom not in result.custom:
            raise OverrideError(f"foods.{name}: custom food '{entry.custom}' is not in a [custom] table")
    return result


def parse_custom(path, key, table):
    """A CustomFood from a [custom."name"] table of label values."""
    if not isinstance(table, dict):
        raise OverrideError(f"{path}: custom.{key}: must be a table of label values")
    values = dict(table)
    values.pop("note", None)
    serving_grams = values.pop("serving_grams", None)
    serving = values.pop("serving", None)
    try:
        return from_label(key, serving_grams, serving, **values)
    except CustomFoodError as error:
        raise OverrideError(f"{path}: custom.{key}: {error}") from error


def parse_parts(path, key, table):
    """{part name: Part} for one whole food."""
    result = {}
    for name, entry in table.items():
        where = f"{path}: parts.{key}.{name}"
        if name not in PART_WORDS:
            raise OverrideError(f"{where}: unknown part; use one of {sorted(PART_WORDS)}")
        if not isinstance(entry, dict) or set(entry) != {"fdc_id", "grams"}:
            raise OverrideError(f"{where}: needs exactly fdc_id and grams")
        fdc_id = entry["fdc_id"]
        grams = entry["grams"]
        if not isinstance(fdc_id, int):
            raise OverrideError(f"{where}: fdc_id must be an FDC ID")
        if not isinstance(grams, (int, float)) or grams <= 0:
            raise OverrideError(f"{where}: grams must be a positive number")
        result[name] = Part(fdc_id=fdc_id, grams=float(grams))
    return result


def all_fdc_ids(overrides):
    """Every FDC ID the overrides name, in any table."""
    ids = set()
    for entry in overrides.foods.values():
        for fdc_id in (entry.fdc_id, entry.volume_fdc_id, entry.cooked_fdc_id, entry.portions_from):
            if fdc_id is not None:
                ids.add(fdc_id)
        ids.update(entry.if_line_has.values())
    for fdc_id, twin in overrides.twins.items():
        ids.add(fdc_id)
        ids.add(twin)
    ids.update(overrides.sizes)
    for fdc_id, parts in overrides.parts.items():
        ids.add(fdc_id)
        for part in parts.values():
            ids.add(part.fdc_id)
    return ids


def missing_foods(overrides, db):
    """Return a message for every FDC ID in overrides that db lacks."""
    problems = []
    for name, entry in overrides.foods.items():
        for key in ("fdc_id", "volume_fdc_id", "cooked_fdc_id", "portions_from"):
            fdc_id = getattr(entry, key)
            if fdc_id is not None and db.food(fdc_id) is None:
                problems.append(f"foods.{name}: {key} {fdc_id} is not in the database")
        for text, fdc_id in entry.if_line_has.items():
            if db.food(fdc_id) is None:
                problems.append(f"foods.{name}: if_line_has '{text}' {fdc_id} is not in the database")
    for fdc_id, twin in overrides.twins.items():
        for value in (fdc_id, twin):
            if db.food(value) is None:
                problems.append(f"twins: {fdc_id} = {twin}: {value} is not in the database")
    for fdc_id in overrides.sizes:
        if db.food(fdc_id) is None:
            problems.append(f"sizes: {fdc_id} is not in the database")
    for fdc_id, parts in overrides.parts.items():
        if db.food(fdc_id) is None:
            problems.append(f"parts: {fdc_id} is not in the database")
        for name, part in parts.items():
            if db.food(part.fdc_id) is None:
                problems.append(f"parts.{fdc_id}.{name}: {part.fdc_id} is not in the database")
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
        cooked_fdc_id=entry.get("cooked_fdc_id"),
        portions_from=entry.get("portions_from"),
        note=entry.get("note"),
        grams=parse_grams(path, name, entry.get("grams", {})),
        if_line_has=parse_if_line_has(path, name, entry.get("if_line_has", {})),
    )
    custom = entry.get("custom")
    if custom is not None:
        others = set(entry) - {"custom", "note"}
        if not isinstance(custom, str) or others:
            raise OverrideError(f"{path}: {name}: custom takes a custom food's name and nothing else but a note")
        override.custom = custom.strip().lower()
        return override
    if override.fdc_id is None and override.portions_from is None and not override.grams:
        raise OverrideError(f"{path}: {name}: set fdc_id, portions_from, grams or custom")
    if override.volume_fdc_id is not None and override.fdc_id is None:
        raise OverrideError(f"{path}: {name}: volume_fdc_id needs fdc_id for weights and counts")
    if override.cooked_fdc_id is not None and override.fdc_id is None:
        raise OverrideError(f"{path}: {name}: cooked_fdc_id needs fdc_id for lines that don't say cooked")
    if override.cooked_fdc_id is not None and override.volume_fdc_id is not None:
        raise OverrideError(f"{path}: {name}: set volume_fdc_id or cooked_fdc_id, not both")
    if override.if_line_has and override.fdc_id is None:
        raise OverrideError(f"{path}: {name}: if_line_has needs fdc_id for lines without that text")
    return override


def parse_if_line_has(path, name, table):
    """{lowercase text: fdc_id} from an if_line_has table."""
    result = {}
    for text, fdc_id in table.items():
        if not text.strip() or not isinstance(fdc_id, int) or isinstance(fdc_id, bool):
            raise OverrideError(f"{path}: {name}: if_line_has needs text = FDC ID")
        result[text.strip().lower()] = fdc_id
    return result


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
