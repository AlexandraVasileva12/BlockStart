"""Перевод скриптов из блоков в текст на Python.

Получается обычная программа для модуля turtle из стандартной библиотеки:
у черепахи те же координаты, что у спрайта (центр 0, 0, ось Y вверх,
угол 0 — вправо, поворот против часовой стрелки), поэтому код можно
скопировать в IDLE и запустить.
"""

import json

from logic.blocks import COLORS, KEYS, ParamError, parse_param
from logic.sprite import HALF_HEIGHT, HALF_WIDTH, SPRITE_RADIUS

INDENT = "    "

# Названия клавиш в модуле turtle (Tk) отличаются от наших.
TK_KEYS = {"space": "space", "left": "Left", "right": "Right", "up": "Up", "down": "Down"}

EDGE_X = HALF_WIDTH - SPRITE_RADIUS
EDGE_Y = HALF_HEIGHT - SPRITE_RADIUS


# Повторный вызов onkey заменяет обработчик клавиши. Для длинных скриптов
# на общей клавише таймер чередует шаги так же, как Interpreter.tick.
_KEY_RUNNER = """def bind_key(key, *scripts):
    active = None

    def press():
        nonlocal active
        jobs = {script(): 0 for script in scripts}
        active = jobs

        def tick():
            if jobs is not active:  # клавиша уже нажата повторно
                return
            now = time.monotonic()
            for steps, resume in list(jobs.items()):
                if now >= resume:
                    try:
                        jobs[steps] = now + next(steps)
                    except StopIteration:
                        del jobs[steps]
            if jobs:
                screen.ontimer(tick, 30)

        tick()

    screen.onkey(press, key)"""


def _value(block, name):
    """Значение параметра в виде текста Python; неверное — с пометкой."""
    spec = block.spec
    param = next(p for p in spec.params if p.name == name)
    raw = block.params.get(name, param.default)
    try:
        value = parse_param(spec, param, raw)
    except ParamError:
        return json.dumps(str(raw), ensure_ascii=False), True
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False), False
    return f"{value:g}" if isinstance(value, float) else str(value), False


def _comment(block):
    text = block.spec.text
    for p in block.spec.params:
        shown = block.params.get(p.name, p.default)
        if p.kind == "key":
            shown = KEYS.get(shown, shown)
        elif p.kind == "color" and shown in COLORS:
            shown = COLORS[shown][0]
        text = text.replace("{" + p.name + "}", str(shown))
    text = text.replace("\r", r"\r").replace("\n", r"\n")
    return f"  # {text}"


class _Writer:
    def __init__(self):
        self.lines = []
        self.uses_move = False
        self.uses_time = False
        self.uses_edge = False
        self.parallel = False

    def block(self, block, level):
        pad = INDENT * level
        line = None
        bad = False
        match block.type:
            case "move":
                v, bad = _value(block, "steps")
                line = f"move({v})"
                self.uses_move = True
            case "turn":
                v, bad = _value(block, "degrees")
                line = f"sprite.left({v})"
            case "goto":
                x, bad_x = _value(block, "x")
                y, bad_y = _value(block, "y")
                bad = bad_x or bad_y
                line = f"sprite.goto({x}, {y})"
            case "say":
                v, bad = _value(block, "text")
                line = f"print({v})"
            case "show":
                line = "sprite.showturtle()"
            case "hide":
                line = "sprite.hideturtle()"
            case "set_color":
                v, bad = _value(block, "color")
                line = f"sprite.color({v})"
            case "wait":
                v, bad = _value(block, "seconds")
                line = f"yield {v}" if self.parallel else f"time.sleep({v})"
                self.uses_time = True
            case "repeat":
                v, bad = _value(block, "times")
                self._header(f"for _ in range({v}):", block, level, bad)
                self._loop_body(block.children, level + 1)
                return
            case "forever":
                self._header("while True:", block, level, False)
                self._loop_body(block.children, level + 1)
                return
            case "if_edge":
                self.uses_edge = True
                self._header("if touching_edge():", block, level, False)
                self.body(block.children, level + 1)
                return
            case _:
                line = f"# блок «{block.spec.title}» здесь не поддерживается"
        mark = "  # ← исправьте значение" if bad else _comment(block)
        self.lines.append(pad + line + mark)
        if self.parallel and block.type != "wait":
            self.lines.append(pad + "yield 0")

    def _loop_body(self, children, level):
        # Даже если все условия ложны, пустая итерация должна отдать ход.
        if not self.parallel or any(b.type not in ("if_edge", "repeat") for b in children):
            self.body(children, level)
            return
        pad = INDENT * level
        if not children:
            self.lines.append(pad + "yield 0")
            return
        self.lines.append(pad + "def iteration():")
        self.body(children, level + 1)
        self.lines.append(pad + INDENT + "yield from ()")
        self.lines.append(pad + "steps = iteration()")
        self.lines.append(pad + "yield next(steps, 0)")
        self.lines.append(pad + "yield from steps")

    def _header(self, line, block, level, bad):
        mark = "  # ← исправьте значение" if bad else _comment(block)
        self.lines.append(INDENT * level + line + mark)

    def body(self, blocks, level):
        if not blocks:
            self.lines.append(INDENT * level + "pass")
        for b in blocks:
            self.block(b, level)


def _function_names(scripts):
    """Имена функций для скриптов: on_start, on_key_space, повторы с номером."""
    names, used = [], {}
    for script in scripts:
        event = script.event
        base = "on_start" if event.type == "on_start" else f"on_key_{event.params.get('key')}"
        used[base] = used.get(base, 0) + 1
        names.append(base if used[base] == 1 else f"{base}_{used[base]}")
    return names


def generate(project):
    """Возвращает текст программы на Python для всего проекта."""
    scripts = project.runnable_scripts()
    if not scripts:
        return ("# Здесь появится код на Python.\n"
                "# Перетащите блок «при запуске» и прицепите к нему команды.\n")

    w = _Writer()
    names = _function_names(scripts)
    handlers = {}
    long_keys = set()
    for script, name in zip(scripts, names):
        if script.event.type == "on_key":
            key = script.event.params["key"]
            handlers.setdefault(key, []).append(name)
            if len(script.body) > 1 or any(b.type in ("repeat", "forever", "wait", "if_edge")
                                          for b in script.body):
                long_keys.add(key)
    shared = {key for key in long_keys if len(handlers[key]) > 1}
    functions = []
    for script, name in zip(scripts, names):
        w.lines = []
        w.parallel = script.event.type == "on_key" and script.event.params["key"] in shared
        w.body(script.body, 1)
        if w.parallel and not any(line.lstrip().startswith("yield ") for line in w.lines):
            w.lines.append(INDENT + "yield from ()")
        head = f"def {name}():{_comment(script.event)}"
        functions.append([head, *w.lines])

    s = project.sprite
    out = []
    if w.uses_move:
        out.append("import math")
    if w.uses_time or shared:
        out.append("import time")
    out += ["import turtle", "",
            "screen = turtle.Screen()",
            f"screen.setup({2 * HALF_WIDTH}, {2 * HALF_HEIGHT})",
            "sprite = turtle.Turtle()",
            "sprite.penup()",
            f"sprite.goto({s.x:.12g}, {s.y:.12g})",
            f"sprite.setheading({s.direction:g})",
            f'sprite.color("{s.color}")']
    if not s.visible:
        out.append("sprite.hideturtle()")
    out.append("")
    if w.uses_move:
        out += ["", "def move(steps):",
                f"{INDENT}rad = math.radians(sprite.heading())",
                f"{INDENT}x = sprite.xcor() + steps * math.cos(rad)",
                f"{INDENT}y = sprite.ycor() + steps * math.sin(rad)",
                f"{INDENT}# Центр спрайта остаётся в пределах сцены.",
                f"{INDENT}x = max(-{HALF_WIDTH}, min({HALF_WIDTH}, x))",
                f"{INDENT}y = max(-{HALF_HEIGHT}, min({HALF_HEIGHT}, y))",
                f"{INDENT}sprite.goto(round(x, 6), round(y, 6))",
                ""]
    if w.uses_edge:
        out += ["", "def touching_edge():",
                f"{INDENT}return abs(sprite.xcor()) >= {EDGE_X} or abs(sprite.ycor()) >= {EDGE_Y}",
                ""]
    if shared:
        out += ["", _KEY_RUNNER, ""]
    for lines in functions:
        out += ["", *lines, ""]
    for key, group in handlers.items():
        if len(group) > 1 and key not in shared:
            out += ["", f"def run_{key}():"]
            out.extend(f"{INDENT}{name}()" for name in group)
            out.append("")
    out.append("")
    for key, group in handlers.items():
        tk_key = TK_KEYS.get(key, key)
        if key in shared:
            out.append(f'bind_key("{tk_key}", {", ".join(group)})')
        else:
            name = group[0] if len(group) == 1 else f"run_{key}"
            out.append(f'screen.onkey({name}, "{tk_key}")')
    if handlers:
        out.append("screen.listen()")
    for script, name in zip(scripts, names):
        if script.event.type == "on_start":
            out.append(f"{name}()")
    out.append("turtle.done()")
    return "\n".join(out) + "\n"
