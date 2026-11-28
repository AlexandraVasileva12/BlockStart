import pytest

from logic.blocks import BLOCK_SPECS, CATEGORIES, Block, ParamError, Project, Script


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
], ids=["not-number", "empty", "not-integer", "negative-times", "x-out-of-stage",
        "wait-too-long", "text-too-long", "unknown-color", "unknown-key"])
def test_bad_params(block_type, name, value, message):
    b = Block.create(block_type)
    with pytest.raises(ParamError, match=message):
        b.set_param(name, value)


def test_error_message_names_block():
    b = Block.create("move")
    with pytest.raises(ParamError, match="«шагнуть на …»"):
        b.set_param("steps", "x")


def make_project():
    """при запуске / шагнуть / повторить [повернуть, сказать] / скрыться"""
    move, turn, say, hide = (Block.create(t) for t in ("move", "turn", "say", "hide"))
    loop = Block.create("repeat")
    loop.children = [turn, say]
    script = Script([Block.create("on_start"), move, loop, hide], 10, 10)
    return Project([script]), script, move, loop, turn, say, hide


def test_locate_nested_block():
    project, script, move, loop, turn, say, hide = make_project()
    blocks, i, owner = project.locate(say)
    assert blocks is loop.children and i == 1 and owner is script


def test_detach_takes_blocks_below():
    project, script, move, loop, turn, say, hide = make_project()
    new = project.detach(move, 200, 50)
    assert [b.type for b in new.blocks] == ["move", "repeat", "hide"]
    assert [b.type for b in script.blocks] == ["on_start"]
    assert (new.x, new.y) == (200, 50)


def test_detach_from_body():
    project, script, move, loop, turn, say, hide = make_project()
    new = project.detach(turn, 0, 0)
    assert loop.children == []
    assert new.blocks == [turn, say]


def test_detach_top_block_moves_script():
    project, script, *_ = make_project()
    same = project.detach(script.blocks[0], 70, 80)
    assert same is script and len(project.scripts) == 1
    assert (script.x, script.y) == (70, 80)


def test_attach_inside_body_and_below():
    project, script, move, loop, turn, say, hide = make_project()
    new = project.detach(hide, 0, 0)
    project.attach(new, loop.children, 0)
    assert loop.children == [hide, turn, say]
    assert len(project.scripts) == 1


def test_event_attach_rules():
    project, script, move, *_ = make_project()
    loose = Script([Block.create("wait")])
    hat = Script([Block.create("on_key")])
    project.scripts += [loose, hat]
    assert not project.can_attach(loose, script.blocks, 0)   # над событием
    assert project.can_attach(loose, script.blocks, 1)
    assert not project.can_attach(hat, script.blocks, 1)     # событие в середину
    assert project.can_attach(hat, loose.blocks, 0)          # событие наверх


def test_remove_block_keeps_blocks_below():
    project, script, move, loop, turn, say, hide = make_project()
    project.remove_block(loop)
    assert [b.type for b in script.blocks] == ["on_start", "move", "hide"]
    project.remove_block(script.blocks[0])
    project.remove_block(move)
    project.remove_block(hide)
    assert project.scripts == []
