"""Add up a recipe's nutrition from its ingredients."""
import re
from dataclasses import dataclass, field

from recipe_nutrition.foods import (
    CARBS,
    CARBS_BY_SUMMATION,
    ENERGY,
    ENERGY_ATWATER_GENERAL,
    ENERGY_ATWATER_SPECIFIC,
    FAT,
    PROTEIN,
)
from recipe_nutrition.grams import NotCounted, text_words, to_grams
from recipe_nutrition.overrides import PART_WORDS, Overrides
from recipe_nutrition.units import is_volume, normalize_unit

# Reported nutrients: key -> USDA nutrient IDs, first one present wins.
# Energy has its own rule (energy_per_100g).
NUTRIENTS = {
    "protein_g": [PROTEIN],
    "fat_g": [FAT],
    "saturated_fat_g": [1258],
    "carbs_g": [CARBS, CARBS_BY_SUMMATION],
    "fiber_g": [1079],
    "sugars_g": [2000, 1063],
    "sodium_mg": [1093],
    "cholesterol_mg": [1253],
}
ENERGY_KEY = "energy_kcal"


@dataclass
class Item:
    """One ingredient line, already split into parts.

    quantity_max: top of a range ("1-2 tbsp"); the middle is used.
    per_item_quantity / per_item_unit: the size of each item, e.g. the
        14.5 oz in "1 (14.5 oz) can"; then grams = quantity x that size.
    fdc_id: the matcher's food; the override table can replace it.
    text: the original line, for reports.
    """
    name: str
    quantity: float | None = None
    unit: str | None = None
    quantity_max: float | None = None
    per_item_quantity: float | None = None
    per_item_unit: str | None = None
    fdc_id: int | None = None
    text: str | None = None


@dataclass
class LineResult:
    """What one line added, or why it was not counted.

    nutrients: {key: amount in this line}; a key is absent when the
        USDA food has no value for it.
    custom: the custom food's name when the line counted one (then
        fdc_id is None and description is that name).
    """
    item: Item
    counted: bool
    reason: str | None = None
    fdc_id: int | None = None
    description: str | None = None
    custom: str | None = None
    grams: float | None = None
    how: str | None = None
    nutrients: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)


@dataclass
class RecipeResult:
    """Totals for the counted lines.

    incomplete: {key: [line text, ...]} for counted lines whose food has
        no value for that nutrient, so the total is too low.
    """
    lines: list
    totals: dict
    servings: float | None = None
    per_serving: dict | None = None
    incomplete: dict = field(default_factory=dict)

    @property
    def not_counted(self):
        return [line for line in self.lines if not line.counted]


def measured_energy(values):
    """kcal per 100 g from Energy, else the Atwater values, or None."""
    for nutrient_id in (ENERGY, ENERGY_ATWATER_SPECIFIC, ENERGY_ATWATER_GENERAL):
        if nutrient_id in values:
            return values[nutrient_id]
    return None


def computed_energy(values):
    """9 x fat + 4 x protein + 4 x carbs per 100 g, or None."""
    fat = values.get(FAT)
    protein = values.get(PROTEIN)
    carbs = values.get(CARBS, values.get(CARBS_BY_SUMMATION))
    if fat is None or protein is None or carbs is None:
        return None
    return 9 * fat + 4 * protein + 4 * carbs


def first_value(values, nutrient_ids):
    for nutrient_id in nutrient_ids:
        if nutrient_id in values:
            return values[nutrient_id]
    return None


def nutrients_per_100g(values, twin_values):
    """Return ({key: amount per 100 g}, notes) for the reported nutrients.

    A nutrient the food lacks comes from its twin, if it has one. Energy:
    the food's measured value, else the twin's, else worked out from fat,
    protein and carbs. Some Foundation foods (butter, oils) have none.
    """
    result = {}
    notes = []
    from_twin = []

    kcal = measured_energy(values)
    if kcal is None and twin_values:
        kcal = measured_energy(twin_values)
        if kcal is not None:
            from_twin.append("calories")
    if kcal is None:
        kcal = computed_energy(values)
        if kcal is not None:
            notes.append("calories worked out from fat, protein and carbs")
    if kcal is not None:
        result[ENERGY_KEY] = kcal

    for key, nutrient_ids in NUTRIENTS.items():
        amount = first_value(values, nutrient_ids)
        if amount is None and twin_values:
            amount = first_value(twin_values, nutrient_ids)
            if amount is not None:
                from_twin.append(key)
        if amount is not None:
            result[key] = amount

    if from_twin:
        notes.append("from the twin food: " + ", ".join(from_twin))
    return result, notes


RAW_OR_COOKED_WORD = re.compile(r"\b(uncooked|raw|dry|cooked)\b", re.IGNORECASE)


def raw_or_cooked_word(item):
    """The line's first of "uncooked", "raw", "dry", "cooked" (lowercase), or None."""
    match = RAW_OR_COOKED_WORD.search(item.text or item.name)
    if match is None:
        return None
    return match.group(1).lower()


def food_for_line_text(item, if_line_has):
    """(text, fdc_id) for the if_line_has text found first in the line, or (None, None)."""
    line = (item.text or item.name).lower()
    best_text = None
    best_at = None
    for text in if_line_has:
        at = line.find(text)
        if at >= 0 and (best_at is None or at < best_at):
            best_text = text
            best_at = at
    if best_text is None:
        return None, None
    return best_text, if_line_has[best_text]


def use_cooked(item):
    """For a food with raw and cooked forms: is this line the cooked one?

    The line's own first such word decides ("1 cup uncooked rice", "4 cups
    cooked chicken (or 1.5 lbs raw)"); else by volume means cooked, by
    weight or count means raw.
    """
    word = raw_or_cooked_word(item)
    if word is not None:
        return word == "cooked"
    return is_volume(normalize_unit(item.unit))


def drained_can_grams(item, quantity, portions, override_grams, line_words):
    """(grams, how) for "2 cans (15 oz) beans, drained", or None.

    A can's net weight includes its liquid, so a drained can uses the
    food's own can weight (override or USDA portion) when it has one.
    """
    if "drained" not in line_words or normalize_unit(item.unit) != "can":
        return None
    if item.per_item_quantity is None:
        return None
    try:
        grams, how = to_grams(quantity, "can", portions, override_grams, line_words=line_words)
    except NotCounted:
        return None
    return grams, f"{how} (drained, not the can's net weight)"


def find_part(item, parts):
    """(part name, Part) for "zest of 1 lemon" or "1 lime, juiced", or (None, None).

    parts: {part name: Part} for the line's food. When the line names
    more than one part, the first one named wins.
    """
    best_name = None
    best_at = None
    text = (item.text or item.name).lower()
    for name in parts:
        for word in PART_WORDS[name]:
            match = re.search(rf"\b{word}\b", text)
            if match is not None and (best_at is None or match.start() < best_at):
                best_name = name
                best_at = match.start()
    if best_name is None:
        return None, None
    return best_name, parts[best_name]


def middle_quantity(item, notes):
    """The line's amount; the middle of a range ("1-2 tbsp"), with a note."""
    quantity = item.quantity
    if quantity is not None and item.quantity_max is not None and item.quantity_max != quantity:
        quantity = (float(quantity) + float(item.quantity_max)) / 2
        notes.append("range: used the middle")
    return quantity


def line_grams(item, quantity, portions, override_grams):
    """(grams, how) for the line, or raise NotCounted."""
    # "2 limes": the ingredient's own name can be its counting word ("1 lime").
    item_words = [normalize_unit(item.name.split()[-1])]
    line_words = text_words(item.text or item.name)
    drained = drained_can_grams(item, quantity, portions, override_grams, line_words)
    if drained is not None:
        return drained
    if item.per_item_quantity is not None:
        each, how = to_grams(item.per_item_quantity, normalize_unit(item.per_item_unit), portions,
                             override_grams, item_words, line_words)
        if quantity is None:
            raise NotCounted("no amount")
        return float(quantity) * each, f"{how}, each"
    return to_grams(quantity, normalize_unit(item.unit), portions, override_grams, item_words, line_words)


def analyze_custom_line(item, food, result):
    """Fill result for a line counted as a custom food (from a label)."""
    result.custom = food.name
    result.description = food.name
    quantity = middle_quantity(item, result.notes)
    try:
        grams, how = line_grams(item, quantity, food.portions(), food.grams())
    except NotCounted as reason:
        result.reason = str(reason).replace("USDA ", "label ")
        return result
    # to_grams names every portion a USDA one; this one is the label's.
    how = how.replace("USDA portion: ", "label serving: ").replace("override: ", "label serving: ")
    factor = grams / 100
    for key, amount in food.per_100g.items():
        result.nutrients[key] = amount * factor
    result.notes.append("from a nutrition label")
    result.counted = True
    result.grams = grams
    result.how = how
    return result


def analyze_line(item, db, overrides):
    """Return the LineResult for one Item."""
    result = LineResult(item=item, counted=False)
    override = overrides.foods.get(item.name.strip(" .").lower())
    if override is not None and override.custom is not None:
        food = overrides.custom.get(override.custom)
        if food is None:
            raise ValueError(f"override for '{item.name}': custom food '{override.custom}' is not in the overrides")
        return analyze_custom_line(item, food, result)

    fdc_id = item.fdc_id
    if override is not None and override.fdc_id is not None:
        fdc_id = override.fdc_id
        text, picked = food_for_line_text(item, override.if_line_has)
        if picked is not None:
            fdc_id = picked
            result.notes.append(f"'{text}' in the line picked the food")
        if override.volume_fdc_id is not None and use_cooked(item):
            fdc_id = override.volume_fdc_id
            result.notes.append("counted as cooked")
        if override.cooked_fdc_id is not None and raw_or_cooked_word(item) == "cooked":
            fdc_id = override.cooked_fdc_id
            result.notes.append("counted as cooked")
    if fdc_id is None:
        result.reason = "no USDA match"
        return result
    part_name, part = find_part(item, overrides.parts.get(fdc_id, {}))
    if part is not None:
        fdc_id = part.fdc_id
        result.notes.append(f"counted the {part_name} only")
    food = db.food(fdc_id)
    if food is None:
        if override is not None and override.fdc_id == fdc_id:
            raise ValueError(f"override for '{item.name}': food {fdc_id} is not in the database")
        result.reason = f"food {fdc_id} is not in the database"
        return result
    result.fdc_id = fdc_id
    result.description = food.description.strip()

    twin_id = overrides.twins.get(fdc_id)
    if twin_id is not None and db.food(twin_id) is None:
        raise ValueError(f"twin of {fdc_id}: food {twin_id} is not in the database")
    if twin_id is None and not db.has_energy(fdc_id):
        # USDA sometimes lists a food twice, once with no values.
        twin_id = db.same_food_with_energy(fdc_id)
        if twin_id is not None:
            result.notes.append(f"USDA lists this food twice: values from FDC {twin_id}")

    values = db.nutrients(fdc_id)
    twin_values = {}
    if twin_id is not None:
        twin_values = db.nutrients(twin_id)
    per_100g, notes = nutrients_per_100g(values, twin_values)
    if ENERGY_KEY not in per_100g:
        # Counting it would add 0 calories without saying so.
        result.reason = f"USDA has no calories for {food.description.strip()} (FDC {fdc_id})"
        return result
    portions_id = fdc_id
    if twin_id is not None:
        portions_id = twin_id
    # Grams per unit: the food's sizes, then the name's own grams on top.
    override_grams = dict(overrides.sizes.get(fdc_id, {}))
    if override is not None:
        if override.portions_from is not None:
            portions_id = override.portions_from
            if db.food(portions_id) is None:
                raise ValueError(f"override for '{item.name}': portions food {portions_id} is not in the database")
        override_grams.update(override.grams)
    if part is not None:
        override_grams["count"] = part.grams
    portions = db.portions(portions_id)
    quantity = middle_quantity(item, result.notes)
    try:
        grams, how = line_grams(item, quantity, portions, override_grams)
    except NotCounted as reason:
        result.reason = str(reason)
        return result

    factor = grams / 100
    for key, amount in per_100g.items():
        result.nutrients[key] = amount * factor
    result.notes.extend(notes)

    result.counted = True
    result.grams = grams
    result.how = how
    return result


def analyze(items, db, overrides=None, servings=None):
    """Add up the nutrition of a list of Items.

    db: a FoodDatabase. overrides: from load_overrides, or None.
    servings: divide the totals by this for per_serving, if given.
    """
    if overrides is None:
        overrides = Overrides()
    if servings is not None and servings <= 0:
        raise ValueError("servings must be more than 0")

    keys = [ENERGY_KEY] + list(NUTRIENTS)
    totals = {key: 0.0 for key in keys}
    incomplete = {}
    lines = []
    for item in items:
        line = analyze_line(item, db, overrides)
        lines.append(line)
        if not line.counted:
            continue
        for key in keys:
            if key in line.nutrients:
                totals[key] += line.nutrients[key]
            else:
                incomplete.setdefault(key, []).append(item.text or item.name)

    per_serving = None
    if servings is not None:
        per_serving = {key: value / servings for key, value in totals.items()}
    return RecipeResult(lines=lines, totals=totals, servings=servings, per_serving=per_serving,
                        incomplete=incomplete)
