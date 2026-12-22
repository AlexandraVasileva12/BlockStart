import json

import pytest

from data.project_file import (
    ProjectFileError,
    load_project,
    project_from_dict,
    project_to_dict,
    save_project,
)
from logic.blocks import Block, Project, Script
from logic.interpreter import Interpreter
from logic.sprite import SpriteState


def sample_project():
    loop = Block.create("repeat", times=4)
    loop.children = [Block.create("move", steps=100), Block.create("turn", degrees=90)]
    main = Script([Block.create("on_start"), Block.create("say", text="Квадрат!"), loop],
                  x=20, y=30)
    key = Script([Block.create("on_key", key="space"),
                  Block.create("set_color", color="green")], x=300, y=30)
    loose = Script([Block.create("wait", seconds=0.5)], x=50, y=400)
    return Project([main, key, loose], SpriteState(x=10, y=-20, direction=90))


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "квадрат.json"
    project = sample_project()
    save_project(project, path)
    loaded = load_project(path)
    assert project_to_dict(loaded) == project_to_dict(project)
    assert loaded.scripts[0].blocks[2].children[0].params == {"steps": 100}


def test_file_is_readable_utf8(tmp_path):
    path = tmp_path / "p.json"
    save_project(sample_project(), path)
    text = path.read_text(encoding="utf-8")
    assert "Квадрат!" in text  # русский текст не превращается в \uXXXX
    assert json.loads(text)["format"] == "blockstart"


def test_loaded_project_runs(tmp_path):
    path = tmp_path / "p.json"
    save_project(sample_project(), path)
    it = Interpreter(load_project(path))
    it.start(0)
    it.run_until_idle()
    assert (round(it.sprite.x), round(it.sprite.y)) == (10, -20)
    assert it.sprite.speech == "Квадрат!"


def test_save_does_not_leave_tmp(tmp_path):
    path = tmp_path / "p.json"
    save_project(sample_project(), path)
    assert [p.name for p in tmp_path.iterdir()] == ["p.json"]


def test_bad_number_preserves_saved_project(tmp_path):
    path = tmp_path / "p.json"
    project = sample_project()
    save_project(project, path)
    original = path.read_bytes()
    move = project.scripts[0].blocks[2].children[0]
    move.params["steps"] = "далеко"
    with pytest.raises(ProjectFileError, match="Скрипт 1, блок 3, вложенный блок 1: .*«шаги»"):
        save_project(project, path)
    assert path.read_bytes() == original
    assert project_to_dict(load_project(path)) == project_to_dict(sample_project())
    assert move.params["steps"] == "далеко"


def test_bad_number_in_loose_block(tmp_path):
    project = sample_project()
    project.scripts[2].blocks[0].params["seconds"] = ""
    with pytest.raises(ProjectFileError, match="Скрипт 3, блок 1: .*«секунды»"):
        save_project(project, tmp_path / "p.json")
    assert not list(tmp_path.iterdir())


def test_missing_file(tmp_path):
    with pytest.raises(ProjectFileError, match="не найден"):
        load_project(tmp_path / "нет.json")


def test_broken_json(tmp_path):
    path = tmp_path / "p.json"
    path.write_text('{"format": "blockstart",\n "scripts": [', encoding="utf-8")
    with pytest.raises(ProjectFileError, match="ошибка JSON в строке 2"):
        load_project(path)


def test_binary_file(tmp_path):
    path = tmp_path / "p.json"
    path.write_bytes(b"\xff\xfe\x00\x81PNG")
    with pytest.raises(ProjectFileError, match="повреждён"):
        load_project(path)


def test_color_array_in_project_file(tmp_path):
    data = project_to_dict(sample_project())
    data["scripts"][1]["blocks"][1]["params"]["color"] = ["green"]
    path = tmp_path / "p.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ProjectFileError, match="Скрипт 2, блок 2: .*параметр «цвет»"):
        load_project(path)


def test_key_array_in_project_file(tmp_path):
    data = project_to_dict(sample_project())
    data["scripts"][1]["blocks"][0]["params"]["key"] = []
    path = tmp_path / "p.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ProjectFileError, match="Скрипт 2, блок 1: .*параметр «клавиша»"):
        load_project(path)


def good():
    return project_to_dict(sample_project())


def broken(change):
    data = good()
    change(data)
    return data


@pytest.mark.parametrize("data, message", [
    ([1, 2, 3], "не похож"),
    (broken(lambda d: d.pop("format")), "отметки формата"),
    (broken(lambda d: d.update(version=99)), "более новой версии"),
    (broken(lambda d: d.pop("scripts")), "нет поля «scripts»"),
    (broken(lambda d: d.update(scripts="много")), "неверный тип"),
    (broken(lambda d: d["scripts"][0].pop("x")), "Скрипт 1: нет поля «x»"),
    (broken(lambda d: d["scripts"][0]["blocks"][1].update(type="fly")),
     "Скрипт 1, блок 2: неизвестный вид блока «fly»"),
    (broken(lambda d: d["scripts"][0]["blocks"][2]["params"].update(times="сто")),
     "блок 3: Блок «повторить … раз»"),
    (broken(lambda d: d["scripts"][0]["blocks"][2]["children"][0]["params"].update(steps=5000)),
     "вложенный блок 1"),
    (broken(lambda d: d["scripts"][0]["blocks"][1]["params"].update(volume=3)),
     "лишний параметр"),
    (broken(lambda d: d["scripts"][1]["blocks"][1].update(children=[{"type": "hide"}])),
     "нельзя вкладывать"),
    (broken(lambda d: d["sprite"].update(color="золотой")), "неизвестный цвет"),
    (broken(lambda d: d["sprite"].update(visible="да")), "неверный тип"),
], ids=["not-a-dict", "no-format", "newer-version", "no-scripts", "scripts-not-list",
        "script-without-x", "unknown-block", "bad-param", "bad-nested-param", "extra-param",
        "children-in-simple-block", "unknown-color", "visible-not-bool"])
def test_invalid_structure(data, message):
    with pytest.raises(ProjectFileError, match=message):
        project_from_dict(data)


def test_sprite_outside_stage_is_clamped():
    data = broken(lambda d: d["sprite"].update(x=9999))
    assert project_from_dict(data).sprite.x == 240


def test_sprite_section_optional():
    data = broken(lambda d: d.pop("sprite"))
    assert project_from_dict(data).sprite == SpriteState()


@pytest.mark.parametrize("version", [True, False, 0, -1, "1", 1.0],
                         ids=["true", "false", "zero", "negative", "string", "float"])
def test_bad_project_version(version, tmp_path):
    path = tmp_path / "version.json"
    path.write_text(json.dumps(broken(lambda d: d.update(version=version))), encoding="utf-8")
    with pytest.raises(ProjectFileError, match="поле «version»"):
        load_project(path)


@pytest.mark.parametrize("value, message", [
    (None, "поле «sprite»"),
    (False, "поле «sprite»"),
    ([], "поле «sprite»"),
    ("", "поле «sprite»"),
    ({}, "Спрайт: нет поля «x»"),
], ids=["null", "false", "array", "string", "empty-object"])
def test_bad_sprite_section(value, message, tmp_path):
    path = tmp_path / "sprite.json"
    path.write_text(json.dumps(broken(lambda d: d.update(sprite=value))), encoding="utf-8")
    with pytest.raises(ProjectFileError, match=message):
        load_project(path)
