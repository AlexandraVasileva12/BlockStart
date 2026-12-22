"""Модель блоков: виды блоков, их параметры, скрипты и проект."""

import re
from dataclasses import dataclass, field

from logic.sprite import SpriteState


class ParamError(ValueError):
    """Неверное значение параметра блока."""


# Цвета спрайта: ключ хранится в файле проекта, подпись видна ученику.
COLORS = {
    "orange": ("оранжевый", "#ff8c1a"),
    "red": ("красный", "#e53935"),
    "green": ("зелёный", "#43a047"),
    "blue": ("синий", "#1e88e5"),
    "purple": ("фиолетовый", "#8e24aa"),
    "black": ("чёрный", "#212121"),
}

# Клавиши для блока «при нажатии клавиши».
KEYS = {
    "space": "пробел",
    "left": "стрелка влево",
    "right": "стрелка вправо",
    "up": "стрелка вверх",
    "down": "стрелка вниз",
    **{ch: ch.upper() for ch in "abcdefghijklmnopqrstuvwxyz"},
}


@dataclass(frozen=True)
class ParamSpec:
    name: str          # имя в файле и в коде Python
    label: str         # подпись для ученика
    kind: str          # int, float, text, color, key
    default: object
    min_value: float | None = None
    max_value: float | None = None


@dataclass(frozen=True)
class BlockSpec:
    type: str
    category: str
    text: str                  # шаблон надписи, параметры в фигурных скобках
    params: tuple = ()
    has_body: bool = False     # блок-«скоба» с вложенными блоками
    is_event: bool = False     # блок-шапка, с которого начинается скрипт

    @property
    def title(self):
        """Надпись блока без значений: «шагнуть на …»."""
        return re.sub(r"\{\w+\}", "…", self.text)


CATEGORIES = ("События", "Движение", "Внешность", "Управление")

BLOCK_SPECS = {spec.type: spec for spec in (
    BlockSpec("on_start", "События", "при запуске", is_event=True),
    BlockSpec("on_key", "События", "при нажатии клавиши {key}",
              (ParamSpec("key", "клавиша", "key", "space"),), is_event=True),

    BlockSpec("move", "Движение", "шагнуть на {steps}",
              (ParamSpec("steps", "шаги", "int", 10, -1000, 1000),)),
    BlockSpec("turn", "Движение", "повернуть на {degrees}°",
              (ParamSpec("degrees", "градусы", "int", 15, -360, 360),)),
    BlockSpec("goto", "Движение", "перейти в x: {x} y: {y}",
              (ParamSpec("x", "x", "int", 0, -240, 240),
               ParamSpec("y", "y", "int", 0, -180, 180))),

    BlockSpec("say", "Внешность", "сказать {text}",
              (ParamSpec("text", "текст", "text", "Привет!", 0, 100),)),
    BlockSpec("show", "Внешность", "показаться"),
    BlockSpec("hide", "Внешность", "скрыться"),
    BlockSpec("set_color", "Внешность", "сменить цвет на {color}",
              (ParamSpec("color", "цвет", "color", "red"),)),

    BlockSpec("repeat", "Управление", "повторить {times} раз",
              (ParamSpec("times", "раз", "int", 10, 0, 1000),), has_body=True),
    BlockSpec("forever", "Управление", "повторять всегда", has_body=True),
    BlockSpec("if_edge", "Управление", "если касается края", has_body=True),
    BlockSpec("wait", "Управление", "ждать {seconds} сек",
              (ParamSpec("seconds", "секунды", "float", 1, 0, 60),)),
)}


def _fmt(number):
    return f"{number:g}"


def parse_param(spec: BlockSpec, param: ParamSpec, value):
    """Проверяет значение параметра и приводит его к нужному типу.

    value может быть строкой из поля ввода или значением из файла.
    """
    where = f"Блок «{spec.title}»: параметр «{param.label}»"
    if param.kind in ("int", "float"):
        if isinstance(value, bool):
            raise ParamError(f"{where} должен быть числом.")
        text = str(value).strip().replace(",", ".")
        try:
            number = float(text)
        except ValueError:
            raise ParamError(f"{where} должен быть числом, а введено «{value}».") from None
        if param.kind == "int":
            if not number.is_integer():
                raise ParamError(f"{where} должен быть целым числом, а введено «{value}».")
            number = int(number)
        if not param.min_value <= number <= param.max_value:
            raise ParamError(f"{where} должен быть от {_fmt(param.min_value)} "
                             f"до {_fmt(param.max_value)}, а введено {_fmt(number)}.")
        return number
    if param.kind == "text":
        if not isinstance(value, str):
            raise ParamError(f"{where} должен быть текстом.")
        if len(value) > param.max_value:
            raise ParamError(f"{where}: текст длиннее {param.max_value} символов.")
        return value
    if param.kind == "color":
        if not isinstance(value, str):
            raise ParamError(f"{where} должен быть строкой с названием цвета.")
        if value not in COLORS:
            raise ParamError(f"{where}: неизвестный цвет «{value}».")
        return value
    if param.kind == "key":
        if not isinstance(value, str):
            raise ParamError(f"{where} должен быть строкой с названием клавиши.")
        if value not in KEYS:
            raise ParamError(f"{where}: неизвестная клавиша «{value}».")
        return value
    raise ParamError(f"{where}: неизвестный вид параметра «{param.kind}».")


@dataclass
class Block:
    type: str
    params: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    @property
    def spec(self) -> BlockSpec:
        return BLOCK_SPECS[self.type]

    @classmethod
    def create(cls, block_type, **params):
        """Новый блок со значениями по умолчанию; params их заменяют."""
        if block_type not in BLOCK_SPECS:
            raise ParamError(f"Неизвестный вид блока «{block_type}».")
        spec = BLOCK_SPECS[block_type]
        values = {p.name: p.default for p in spec.params}
        values.update(params)
        return cls(block_type, values)

    def set_param(self, name, value):
        param = next((p for p in self.spec.params if p.name == name), None)
        if param is None:
            raise ParamError(f"У блока «{self.spec.title}» нет параметра «{name}».")
        self.params[name] = parse_param(self.spec, param, value)

    def validate(self):
        """Проверяет параметры блока и всех вложенных блоков."""
        for param in self.spec.params:
            if param.name not in self.params:
                raise ParamError(f"У блока «{self.spec.title}» не задан параметр «{param.label}».")
            self.params[param.name] = parse_param(self.spec, param, self.params[param.name])
        for child in self.children:
            child.validate()


@dataclass
class Script:
    """Столбик сцепленных блоков. Первый блок — событие, если скрипт исполняемый."""
    blocks: list = field(default_factory=list)
    x: float = 0
    y: float = 0

    @property
    def event(self):
        if self.blocks and self.blocks[0].spec.is_event:
            return self.blocks[0]
        return None

    @property
    def body(self):
        return self.blocks[1:] if self.event else self.blocks


@dataclass
class Project:
    scripts: list = field(default_factory=list)
    sprite: SpriteState = field(default_factory=SpriteState)

    def runnable_scripts(self):
        return [s for s in self.scripts if s.event is not None]

    # ----- правка скриптов мышью -----

    def locate(self, block):
        """Находит список, в котором лежит блок: (список, индекс, скрипт)."""
        def search(blocks):
            for i, b in enumerate(blocks):
                if b is block:
                    return blocks, i
                found = search(b.children)
                if found:
                    return found
            return None

        for script in self.scripts:
            found = search(script.blocks)
            if found:
                return (*found, script)
        raise ValueError("блок не найден в проекте")

    def detach(self, block, x, y):
        """Отрывает блок вместе с блоками под ним в отдельный скрипт."""
        blocks, i, script = self.locate(block)
        if blocks is script.blocks and i == 0:
            script.x, script.y = x, y
            return script
        new = Script(blocks[i:], x, y)
        del blocks[i:]
        self.scripts.append(new)
        return new

    def can_attach(self, script, target, index):
        """Можно ли вставить скрипт в список target на место index.

        Событие ставится только наверх скрипта без события,
        а над событием ничего поставить нельзя.
        """
        owner = next((s for s in self.scripts if s.blocks is target), None)
        if script.event is not None:
            return owner is not None and index == 0 and owner.event is None
        if owner is not None and index == 0 and owner.event is not None:
            return False
        return True

    def attach(self, script, target, index):
        """Вставляет блоки скрипта в target; сам скрипт исчезает."""
        target[index:index] = script.blocks
        self.scripts.remove(script)

    def remove_block(self, block):
        """Удаляет один блок (с вложенными), блоки под ним поднимаются."""
        blocks, i, script = self.locate(block)
        del blocks[i]
        if not script.blocks:
            self.scripts.remove(script)
