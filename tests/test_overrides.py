import pytest

from recipe_nutrition.overrides import OverrideError, load_default_overrides, load_overrides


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


def test_portions_table(tmp_path):
    path = write(tmp_path, '[portions]\n789828 = 173430\n')
    assert load_overrides(path).portions == {789828: 173430}


def test_portions_table_needs_ids(tmp_path):
    path = write(tmp_path, '[portions]\nbutter = 173430\n')
    with pytest.raises(OverrideError, match="two FDC IDs"):
        load_overrides(path)


def test_unknown_table_fails(tmp_path):
    path = write(tmp_path, '[food.flour]\nfdc_id = 1\n')
    with pytest.raises(OverrideError, match="unknown tables"):
        load_overrides(path)


def test_shipped_table_loads():
    assert load_default_overrides().foods
