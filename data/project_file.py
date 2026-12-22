"""Сохранение и открытие проекта в формате JSON."""

import json
import os

from logic.blocks import BLOCK_SPECS, COLORS, Block, ParamError, Project, Script
from logic.sprite import SpriteState

FORMAT_NAME = "blockstart"
FORMAT_VERSION = 1
FILE_FILTER = "Проект БлокСтарт (*.json)"


class ProjectFileError(Exception):
    """Файл проекта нельзя открыть или сохранить; текст понятен ученику."""


# ---------- проект -> словарь ----------

def block_to_dict(block):
    data = {"type": block.type, "params": dict(block.params)}
    if block.spec.has_body:
        data["children"] = [block_to_dict(b) for b in block.children]
    return data


def project_to_dict(project):
    s = project.sprite
    return {
        "format": FORMAT_NAME,
        "version": FORMAT_VERSION,
        "sprite": {"x": s.x, "y": s.y, "direction": s.direction,
                   "visible": s.visible, "color": s.color},
        "scripts": [
            {"x": script.x, "y": script.y,
             "blocks": [block_to_dict(b) for b in script.blocks]}
            for script in project.scripts
        ],
    }


# ---------- словарь -> проект, с проверкой ----------

def _need(data, key, kind, where):
    if not isinstance(data, dict) or key not in data:
        raise ProjectFileError(f"{where}: нет поля «{key}».")
    value = data[key]
    # bool в Python тоже int, поэтому числа проверяем отдельно
    if kind is float:
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
    else:
        ok = isinstance(value, kind)
    if not ok:
        raise ProjectFileError(f"{where}: поле «{key}» имеет неверный тип.")
    return value


def block_from_dict(data, where):
    block_type = _need(data, "type", str, where)
    if block_type not in BLOCK_SPECS:
        raise ProjectFileError(f"{where}: неизвестный вид блока «{block_type}».")
    spec = BLOCK_SPECS[block_type]
    params = data.get("params", {})
    if not isinstance(params, dict):
        raise ProjectFileError(f"{where}: поле «params» должно быть объектом.")
    block = Block(block_type, dict(params))
    try:
        unknown = set(params) - {p.name for p in spec.params}
        if unknown:
            raise ParamError(f"лишний параметр «{sorted(unknown)[0]}»")
        block.validate()
    except ParamError as err:
        raise ProjectFileError(f"{where}: {err}") from None
    children = data.get("children", [])
    if not isinstance(children, list):
        raise ProjectFileError(f"{where}: поле «children» должно быть списком.")
    if children and not spec.has_body:
        raise ProjectFileError(f"{where}: в блок «{spec.title}» нельзя вкладывать блоки.")
    block.children = [block_from_dict(c, f"{where}, вложенный блок {i}")
                      for i, c in enumerate(children, 1)]
    return block


def project_from_dict(data):
    if not isinstance(data, dict):
        raise ProjectFileError("Файл не похож на проект БлокСтарт.")
    if data.get("format") != FORMAT_NAME:
        raise ProjectFileError("Файл не похож на проект БлокСтарт: нет отметки формата.")
    version = data.get("version")
    if type(version) is not int or version < 1:
        raise ProjectFileError("Проект: поле «version» должно быть положительным целым числом.")
    if version > FORMAT_VERSION:
        raise ProjectFileError("Файл сохранён в более новой версии программы.")

    sprite = SpriteState()
    if "sprite" in data:
        sp = _need(data, "sprite", dict, "Проект")
        where = "Спрайт"
        sprite = SpriteState(
            x=_need(sp, "x", float, where), y=_need(sp, "y", float, where),
            direction=_need(sp, "direction", float, where),
            visible=_need(sp, "visible", bool, where),
            color=_need(sp, "color", str, where),
        )
        if sprite.color not in COLORS:
            raise ProjectFileError(f"{where}: неизвестный цвет «{sprite.color}».")
        sprite.goto(sprite.x, sprite.y)  # координаты за сценой прижимаются к краю

    scripts = []
    for i, item in enumerate(_need(data, "scripts", list, "Проект"), 1):
        where = f"Скрипт {i}"
        x = _need(item, "x", float, where)
        y = _need(item, "y", float, where)
        blocks = [block_from_dict(b, f"{where}, блок {j}")
                  for j, b in enumerate(_need(item, "blocks", list, where), 1)]
        scripts.append(Script(blocks, x, y))
    return Project(scripts, sprite)


# ---------- файлы ----------

def save_project(project, path):
    data = project_to_dict(project)
    # До записи проверяем, что проект можно будет открыть, включая несцепленные блоки.
    project_from_dict(data)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    tmp = f"{path}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        # сначала пишем во временный файл, чтобы при сбое не испортить старый
        os.replace(tmp, path)
    except OSError as err:
        raise ProjectFileError(f"Не удалось сохранить файл: {err.strerror}.") from None


def load_project(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise ProjectFileError("Файл не найден.") from None
    except UnicodeDecodeError:
        raise ProjectFileError("Файл повреждён: это не текстовый файл.") from None
    except json.JSONDecodeError as err:
        raise ProjectFileError(f"Файл повреждён: ошибка JSON в строке {err.lineno}.") from None
    except OSError as err:
        raise ProjectFileError(f"Не удалось открыть файл: {err.strerror}.") from None
    return project_from_dict(data)
