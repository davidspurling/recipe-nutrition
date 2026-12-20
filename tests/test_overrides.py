import pytest

from recipe_nutrition.overrides import (
    Override,
    OverrideError,
    Overrides,
    load_default_overrides,
    load_overrides,
    missing_foods,
)


def write(tmp_path, text, name="overrides.toml"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_load_entry(tmp_path):
    path = write(tmp_path, """
[foods."Lemon Zest"]
fdc_id = 167747
grams = { count = 2, Tbsp = 6 }
note = "zest of one lemon"
""")
    overrides = load_overrides(path)

    entry = overrides.foods["lemon zest"]
    assert entry.fdc_id == 167747
    assert entry.grams == {"count": 2.0, "tablespoon": 6.0}


def test_later_file_wins(tmp_path):
    first = write(tmp_path, '[foods.flour]\nfdc_id = 1\n', "a.toml")
    second = write(tmp_path, '[foods.flour]\nfdc_id = 2\n', "b.toml")
    assert load_overrides(first, second).foods["flour"].fdc_id == 2


def test_unknown_key_fails(tmp_path):
    path = write(tmp_path, '[foods.flour]\nfdcid = 1\n')
    with pytest.raises(OverrideError, match="unknown keys"):
        load_overrides(path)


def test_empty_entry_fails(tmp_path):
    path = write(tmp_path, '[foods.flour]\nnote = "nothing"\n')
    with pytest.raises(OverrideError, match="set fdc_id"):
        load_overrides(path)


def test_bad_grams_fails(tmp_path):
    path = write(tmp_path, '[foods.flour]\ngrams = { cup = 0 }\n')
    with pytest.raises(OverrideError, match="positive number"):
        load_overrides(path)


def test_twins_table(tmp_path):
    path = write(tmp_path, '[twins]\n789828 = 173430\n')
    assert load_overrides(path).twins == {789828: 173430}


def test_twins_table_needs_ids(tmp_path):
    path = write(tmp_path, '[twins]\nbutter = 173430\n')
    with pytest.raises(OverrideError, match="two FDC IDs"):
        load_overrides(path)


def test_unknown_table_fails(tmp_path):
    path = write(tmp_path, '[food.flour]\nfdc_id = 1\n')
    with pytest.raises(OverrideError, match="unknown tables"):
        load_overrides(path)


def test_shipped_table_loads():
    assert load_default_overrides().foods


def test_missing_foods(db):
    overrides = Overrides(
        foods={"flour": Override(fdc_id=1), "cake": Override(fdc_id=998, portions_from=3)},
        twins={2: 3, 4: 999},
    )
    assert missing_foods(overrides, db) == [
        "foods.cake: fdc_id 998 is not in the database",
        "twins: 4 = 999: 999 is not in the database",
    ]


def test_sizes_table(tmp_path):
    path = write(tmp_path, '[sizes]\n333281 = { can = 411, Pkg = 7 }\n')
    assert load_overrides(path).sizes == {333281: {"can": 411.0, "package": 7.0}}


def test_sizes_table_needs_unit_grams(tmp_path):
    path = write(tmp_path, '[sizes]\n333281 = 411\n')
    with pytest.raises(OverrideError, match="unit = grams"):
        load_overrides(path)


def test_volume_fdc_id_needs_fdc_id(tmp_path):
    path = write(tmp_path, '[foods.rice]\nvolume_fdc_id = 2\ngrams = { cup = 1 }\n')
    with pytest.raises(OverrideError, match="volume_fdc_id needs fdc_id"):
        load_overrides(path)


def test_parts_load(tmp_path):
    path = write(tmp_path, '[parts.8]\nzest = { fdc_id = 1, grams = 4 }\njuice = { fdc_id = 2, grams = 44 }\n')
    parts = load_overrides(path).parts[8]
    assert parts["juice"].fdc_id == 2
    assert parts["zest"].grams == 4.0


@pytest.mark.parametrize("body, message", [
    ('[parts.8]\npulp = { fdc_id = 1, grams = 4 }\n', "unknown part"),
    ('[parts.8]\nzest = { fdc_id = 1 }\n', "exactly fdc_id and grams"),
    ('[parts.8]\nzest = { fdc_id = 1, grams = 0 }\n', "positive"),
])
def test_bad_parts_fail(tmp_path, body, message):
    with pytest.raises(OverrideError, match=message):
        load_overrides(write(tmp_path, body))


@pytest.mark.parametrize("body, message", [
    ('[foods.macaroni]\ncooked_fdc_id = 2\ngrams = { cup = 1 }\n', "cooked_fdc_id needs fdc_id"),
    ('[foods.macaroni]\nfdc_id = 1\nvolume_fdc_id = 2\ncooked_fdc_id = 3\n', "not both"),
])
def test_bad_cooked_fdc_id_fails(tmp_path, body, message):
    with pytest.raises(OverrideError, match=message):
        load_overrides(write(tmp_path, body))


def test_if_line_has_loads(tmp_path):
    path = write(tmp_path, '[foods.beef]\nfdc_id = 1\nif_line_has = { "95%" = 2, "Extra Lean" = 3 }\n')
    assert load_overrides(path).foods["beef"].if_line_has == {"95%": 2, "extra lean": 3}


@pytest.mark.parametrize("body", [
    '[foods.beef]\nif_line_has = { "95%" = 2 }\ngrams = { cup = 1 }\n',    # no fdc_id
    '[foods.beef]\nfdc_id = 1\nif_line_has = { "95%" = "lean" }\n',
])
def test_bad_if_line_has_fails(tmp_path, body):
    with pytest.raises(OverrideError, match="if_line_has"):
        load_overrides(write(tmp_path, body))


def test_cooked_fdc_id_loads(tmp_path):
    entry = load_overrides(write(tmp_path, '[foods.macaroni]\nfdc_id = 1\ncooked_fdc_id = 3\n')).foods["macaroni"]
    assert entry.cooked_fdc_id == 3


@pytest.mark.parametrize("name, fdc_id, volume_fdc_id", [
    ("rice", 168877, 168878),                # matched Rice, cooked, NFS
    ("cherry tomatoes", 170457, None),       # matched Cherries, raw
    ("dijon mustard", 172234, None),         # matched Mustard greens, raw
    ("cannellini beans", 2644287, None),     # matched dry beans
    ("brown rice", 169703, 169704),          # "cooked" picks the cooked food
    ("spaghetti", 169736, 169737),           # matched Spaghetti sauce
    ("pasta", 169736, 169737),               # matched Pasta, cooked
    ("lasagna noodles", 169736, None),       # matched Macaroni or noodles with cheese
])
def test_shipped_table_fixes_eatright_matches(name, fdc_id, volume_fdc_id):
    override = load_default_overrides().foods[name]
    assert override.fdc_id == fdc_id
    assert override.volume_fdc_id == volume_fdc_id


def test_shipped_table_twins_foods_with_no_calories():
    # Foundation foods with no energy value at all (2026-12-20).
    twins = load_default_overrides().twins
    for fdc_id in [748608, 748278, 748323, 748366, 1750348, 1750349, 1750350, 1750351, 321505]:
        assert fdc_id in twins
