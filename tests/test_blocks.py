import pytest

from logic.blocks import BLOCK_SPECS, CATEGORIES, Block, ParamError


def test_all_categories_have_blocks():
    used = {spec.category for spec in BLOCK_SPECS.values()}
    assert used == set(CATEGORIES)
    assert len(BLOCK_SPECS) == 13


def test_defaults_are_valid():
    for block_type in BLOCK_SPECS:
        Block.create(block_type).validate()


@pytest.mark.parametrize("text, expected", [("25", 25), (" -7 ", -7), ("3.0", 3)])
def test_int_param_from_text(text, expected):
    b = Block.create("move")
    b.set_param("steps", text)
    assert b.params["steps"] == expected


def test_float_param_accepts_comma():
    b = Block.create("wait")
    b.set_param("seconds", "0,5")
    assert b.params["seconds"] == 0.5


@pytest.mark.parametrize("block_type, name, value, message", [
    ("move", "steps", "abc", "должен быть числом"),
    ("move", "steps", "", "должен быть числом"),
    ("repeat", "times", "2.5", "целым"),
    ("repeat", "times", "-1", "от 0 до 1000"),
    ("goto", "x", "500", "от -240 до 240"),
    ("wait", "seconds", "100", "от 0 до 60"),
    ("say", "text", "а" * 101, "длиннее"),
    ("set_color", "color", "розовый", "неизвестный цвет"),
    ("on_key", "key", "F13", "неизвестная клавиша"),
])
def test_bad_params(block_type, name, value, message):
    b = Block.create(block_type)
    with pytest.raises(ParamError, match=message):
        b.set_param(name, value)


def test_error_message_names_block():
    b = Block.create("move")
    with pytest.raises(ParamError, match="«шагнуть на …»"):
        b.set_param("steps", "x")
