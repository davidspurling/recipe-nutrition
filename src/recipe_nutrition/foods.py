"""Read foods, nutrients and portion weights from the built database."""
import os
import re
import sqlite3
from dataclasses import dataclass
from fractions import Fraction

from recipe_nutrition.units import normalize_unit

ENERGY = 1008
ENERGY_ATWATER_SPECIFIC = 2048
ENERGY_ATWATER_GENERAL = 2047
PROTEIN = 1003
FAT = 1004
CARBS = 1005
CARBS_BY_SUMMATION = 1050

# "1 cup, NFS", "1/2 cup", "1.5 oz" at the start of an FNDDS portion text.
LEADING_NUMBER = re.compile(r"^(\d+\s*/\s*\d+|\d+(?:\.\d+)?)\s+(.*)$")
MEASURE_WORDS = re.compile(r"fl oz|[a-z]+", re.IGNORECASE)


@dataclass
class Portion:
    """One household measure of a food.

    words: the first two words of the measure before any comma or
        bracket, as standard unit names, e.g. ["cup", "slice"] for
        "cup slices", ["each", "large"], or ["cup"] for "cup, halves".
    grams: grams in one of this measure.
    text: the measure as USDA wrote it, for notes.
    """
    words: list
    grams: float
    text: str


@dataclass
class Food:
    fdc_id: int
    data_type: str
    description: str


class FoodDatabase:
    """The SQLite file built by recipe-nutrition-import."""

    def __init__(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"nutrition database not found: {path}")
        self.conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)

    def close(self):
        self.conn.close()

    def food(self, fdc_id):
        """Return the Food, or None if the database doesn't have it."""
        row = self.conn.execute(
            "SELECT fdc_id, data_type, description FROM food WHERE fdc_id = ?", (fdc_id,)
        ).fetchone()
        if row is None:
            return None
        return Food(*row)

    def search(self, query, limit=20):
        """Foods whose description has every word of query.

        Case doesn't matter, and a word's plural finds the singular too
        ("eggs" finds "Egg, whole, raw"). Foods whose description starts
        with the first word come first ("Egg, whole, raw" before "Eggnog"
        and "Bread, egg"), then shorter ones: they are usually the plain
        food ("Butter, without salt" before "Butter, light, stick, with
        salt"). An empty query finds nothing.
        """
        words = [search_word(word) for word in query.lower().split()]
        words = [word for word in words if word]
        if not words:
            return []
        where = " AND ".join("lower(description) LIKE ?" for _ in words)
        first = words[0]
        starts_with_first = ("CASE WHEN lower(description) = ? OR lower(description) LIKE ? "
                             "OR lower(description) LIKE ? THEN 0 ELSE 1 END")
        rows = self.conn.execute(
            f"SELECT fdc_id, data_type, description FROM food WHERE {where} "
            f"ORDER BY {starts_with_first}, length(description), description LIMIT ?",
            [f"%{word}%" for word in words] + [first, f"{first},%", f"{first} %", limit],
        )
        return [Food(*row) for row in rows]

    def nutrients(self, fdc_id):
        """Return {nutrient_id: amount per 100 g}."""
        rows = self.conn.execute(
            "SELECT nutrient_id, amount FROM food_nutrient WHERE fdc_id = ?", (fdc_id,)
        )
        return dict(rows.fetchall())

    def has_energy(self, fdc_id):
        """True if the food has a calorie value (Energy or an Atwater one)."""
        row = self.conn.execute(
            "SELECT 1 FROM food_nutrient WHERE fdc_id = ? AND nutrient_id IN (?, ?, ?)",
            (fdc_id, ENERGY, ENERGY_ATWATER_SPECIFIC, ENERGY_ATWATER_GENERAL),
        ).fetchone()
        return row is not None

    def same_food_with_energy(self, fdc_id):
        """Another food with the same description that has calories, or None.

        USDA sometimes lists one food twice, once without nutrients
        ("Pasta, dry, whole grain, spaghetti" 2758999 is empty, 2759000
        has its values). Case and outer spaces don't matter; the lowest
        FDC ID wins when there are several.
        """
        food = self.food(fdc_id)
        if food is None:
            return None
        rows = self.conn.execute(
            "SELECT fdc_id FROM food WHERE lower(trim(description)) = ? AND fdc_id != ? ORDER BY fdc_id",
            (food.description.strip().lower(), fdc_id),
        )
        for (other_id,) in rows.fetchall():
            if self.has_energy(other_id):
                return other_id
        return None

    def portions(self, fdc_id):
        """Return the food's household measures as Portions, in USDA order."""
        rows = self.conn.execute(
            "SELECT amount, unit, description, modifier, gram_weight FROM portion WHERE fdc_id = ? ORDER BY rowid",
            (fdc_id,),
        )
        result = []
        for amount, unit, description, modifier, gram_weight in rows:
            portion = make_portion(amount, unit, description, modifier, gram_weight)
            if portion is not None:
                result.append(portion)
        return result


def search_word(word):
    """One search word without punctuation or a plural "s" ("eggs," -> "egg")."""
    word = word.strip(".,;:()\"'")
    word = word.replace("%", "").replace("_", "")      # LIKE wildcards
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        word = word[:-1]
    return word


def make_portion(amount, unit, description, modifier, gram_weight):
    """Turn one portion row into a Portion, or None if it can't be used.

    The three USDA data types store the measure differently:
    SR Legacy: amount 1.0, unit "undetermined", modifier "cup, chopped".
    Foundation: amount 1.0, unit "cup", modifier "shredded".
    FNDDS: no amount, description "1 cup, NFS", modifier is a code.
    """
    if amount is None:
        if description is None:
            return None
        match = LEADING_NUMBER.match(description.strip())
        if match is None:
            return None
        count = float(Fraction(match.group(1).replace(" ", "")))
        text = match.group(2)
    else:
        count = amount
        parts = []
        if unit and unit != "undetermined":
            parts.append(unit)
        if modifier:
            parts.append(modifier)
        elif description:
            parts.append(description)
        text = " ".join(parts)
    if count <= 0 or not text:
        return None
    # Only the measure itself: "large (2-1/4 per lb)" -> large;
    # "cup, halves" -> cup; "each large" -> each, large.
    head = re.split(r"[,(]", text, maxsplit=1)[0]
    words = []
    for word in MEASURE_WORDS.findall(head)[:2]:
        words.append(normalize_unit(word))
    if not words:
        return None
    return Portion(words=words, grams=gram_weight / count, text=text)
