import math
import sys
import types

import pytest

from data.project_file import load_project, save_project
from logic.blocks import Block, Project, Script
from logic.codegen import generate
from logic.interpreter import Interpreter
from logic.sprite import SpriteState


def block(block_type, children=(), **params):
    b = Block.create(block_type, **params)
    b.children = list(children)
    return b


def start(*blocks):
    return Script([Block.create("on_start"), *blocks])


class FakeTurtle:
    """Заменяет turtle.Turtle: запоминает положение, ничего не рисует."""

    def __init__(self):
        self.x = self.y = self._heading = 0.0
        self.visible = True
        self.pen_color = None

    def penup(self):
        pass

    def forward(self, d):
        self.x += d * math.cos(math.radians(self._heading))
        self.y += d * math.sin(math.radians(self._heading))

    def left(self, a):
        self._heading = (self._heading + a) % 360

    def setheading(self, a):
        self._heading = a

    def heading(self):
        return self._heading

    def goto(self, x, y):
        self.x, self.y = x, y

    def xcor(self):
        return self.x

    def ycor(self):
        return self.y

    def color(self, c):
        self.pen_color = c

    def showturtle(self):
        self.visible = True

    def hideturtle(self):
        self.visible = False


class FakeScreen:
    def __init__(self):
        self.keys = {}
        self.timers = []
        self.now = 0.0

    def ontimer(self, fn, delay):
        self.timers.append((self.now + delay / 1000, fn))

    def advance(self):
        self.now, fn = self.timers.pop(0)
        fn()

    def setup(self, w, h):
        pass

    def onkey(self, fn, key):
        self.keys[key] = fn

    def listen(self):
        pass


def run_generated(code, monkeypatch):
    """Выполняет сгенерированный код с поддельными turtle и time."""
    fake = types.ModuleType("turtle")
    fake.Turtle = FakeTurtle
    screen = FakeScreen()
    fake.Screen = lambda: screen
    fake.done = lambda: None
    fake_time = types.ModuleType("time")
    fake_time.sleep = lambda s: None
    fake_time.monotonic = lambda: screen.now
    monkeypatch.setitem(sys.modules, "turtle", fake)
    monkeypatch.setitem(sys.modules, "time", fake_time)
    scope = {}
    exec(compile(code, "<generated>", "exec"), scope)
    return scope["sprite"], screen


def test_empty_project_gives_hint():
    assert generate(Project()).startswith("# Здесь появится код")


def test_simple_lines_and_comments():
    code = generate(Project([start(block("move", steps=10), block("say", text="Привет"),
                                   block("wait", seconds=0.5))]))
    assert "def on_start():  # при запуске" in code
    assert "    move(10)  # шагнуть на 10" in code
    assert '    print("Привет")  # сказать Привет' in code
    assert "    time.sleep(0.5)" in code
    color = generate(Project([start(block("set_color", color="green"))]))
    assert 'sprite.color("green")  # сменить цвет на зелёный' in color
    assert code.startswith("import math\nimport time\nimport turtle")
    assert "def move(steps):" in code
    assert "def move(" not in color and "import math" not in color
    assert code.rstrip().endswith("on_start()\nturtle.done()")


def test_loops_and_condition():
    loop = block("forever", children=[
        block("move", steps=5),
        block("if_edge", children=[block("turn", degrees=180)]),
    ])
    code = generate(Project([start(loop)]))
    assert "    while True:  # повторять всегда" in code
    assert "        if touching_edge():  # если касается края" in code
    assert "            sprite.left(180)" in code
    assert "def touching_edge():" in code


def test_empty_body_gets_pass():
    code = generate(Project([start(block("repeat", times=3))]))
    assert "    for _ in range(3):  # повторить 3 раз\n        pass" in code


def test_key_scripts():
    a = Script([Block.create("on_key", key="space"), block("hide")])
    b = Script([Block.create("on_key", key="left"), block("turn", degrees=15)])
    c = Script([Block.create("on_key", key="space"), block("show")])
    code = generate(Project([a, b, c]))
    assert code.count('screen.onkey(run_space, "space")') == 1
    assert "def run_space():\n    on_key_space()\n    on_key_space_2()" in code
    assert 'screen.onkey(on_key_left, "Left")' in code
    assert "screen.listen()" in code
    assert "on_start()" not in code


def test_loose_blocks_are_skipped():
    loose = Script([block("move", steps=99)])
    code = generate(Project([start(block("move", steps=1)), loose]))
    assert "move(99)" not in code


def test_quotes_in_text_are_escaped():
    code = generate(Project([start(block("say", text='Он сказал "да"'))]))
    compile(code, "<generated>", "exec")
    assert r'print("Он сказал \"да\"")' in code


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_say_with_line_break_from_file(line_break, tmp_path, monkeypatch, capsys):
    text = f"Строка 1{line_break}Строка 2"
    path = tmp_path / "speech.json"
    save_project(Project([start(block("say", text=text))]), path)

    code = generate(load_project(path))
    run_generated(code, monkeypatch)
    assert capsys.readouterr().out == text + "\n"


def test_bad_param_is_marked_but_code_compiles():
    b = block("move")
    b.params["steps"] = "много"
    code = generate(Project([start(b)]))
    compile(code, "<generated>", "exec")
    assert "исправьте значение" in code


@pytest.mark.parametrize("blocks", [
    [block("move", steps=50), block("turn", degrees=90), block("move", steps=30)],
    [block("repeat", times=4, children=[block("move", steps=100), block("turn", degrees=90)])],
    [block("goto", x=-100, y=50), block("turn", degrees=-45),
     block("repeat", times=3, children=[block("move", steps=10), block("wait", seconds=1)])],
    [block("goto", x=230, y=0), block("if_edge", children=[block("turn", degrees=180)]),
     block("move", steps=20)],
    [block("set_color", color="blue"), block("hide")],
], ids=["move-turn", "square", "goto-wait", "edge-bounce", "looks"])
def test_generated_code_matches_interpreter(blocks, monkeypatch):
    """Сгенерированная программа приводит спрайт туда же, куда интерпретатор."""
    project = Project([start(*blocks)], SpriteState(x=10, y=-20, direction=30))
    code = generate(project)
    turtle_sprite, _ = run_generated(code, monkeypatch)

    it = Interpreter(project, SpriteState(x=10, y=-20, direction=30))
    it.start(0)
    it.run_until_idle(dt=1)
    s = it.sprite
    assert turtle_sprite.x == pytest.approx(s.x, abs=1e-4)
    assert turtle_sprite.y == pytest.approx(s.y, abs=1e-4)
    assert turtle_sprite.heading() % 360 == pytest.approx(s.direction)
    assert turtle_sprite.visible == s.visible
    assert turtle_sprite.pen_color == s.color


@pytest.mark.parametrize("direction, steps, expected", [
    (0, 300, (240, 0)),
    (0, -300, (-240, 0)),
    (90, 300, (0, 180)),
    (90, -300, (0, -180)),
    (45, 300, (212.132034, 180)),
])
def test_move_stays_on_stage(direction, steps, expected, monkeypatch):
    project = Project([start(block("move", steps=steps))], SpriteState(direction=direction))
    sprite, _ = run_generated(generate(project), monkeypatch)
    it = Interpreter(project)
    it.start(0)
    it.run_until_idle()
    assert (it.sprite.x, it.sprite.y) == expected
    assert (sprite.x, sprite.y) == expected


@pytest.mark.parametrize("direction, steps, turn", [
    (0, 221, 0), (0, 222, 180),
    (90, 161, 0), (90, 162, 180),
])
def test_turn_at_stage_edge(direction, steps, turn, monkeypatch):
    # При проверке касания учитывается радиус спрайта, а не только его центр.
    script = start(block("move", steps=steps),
                   block("if_edge", children=[block("turn", degrees=180)]),
                   block("move", steps=10))
    project = Project([script], SpriteState(direction=direction))
    sprite, _ = run_generated(generate(project), monkeypatch)
    it = Interpreter(project)
    it.start(0)
    it.run_until_idle()
    assert sprite.heading() == it.sprite.direction == direction + turn
    assert (sprite.x, sprite.y) == (it.sprite.x, it.sprite.y)


def test_generated_key_handler_runs(monkeypatch):
    script = Script([Block.create("on_key", key="up"), block("move", steps=25)])
    sprite, screen = run_generated(generate(Project([script])), monkeypatch)
    screen.keys["Up"]()
    assert sprite.x == pytest.approx(25)


def key_script(*blocks):
    return Script([Block.create("on_key", key="space"), *blocks])


def test_shared_key_runs_both_scripts(monkeypatch):
    project = Project([key_script(block("move", steps=10)),
                       key_script(block("move", steps=20))])
    sprite, screen = run_generated(generate(project), monkeypatch)
    it = Interpreter(project)
    it.start(0)
    for n in (1, 2):
        it.press_key("space", n)
        it.tick(n)
        screen.keys["space"]()
        assert sprite.x == it.sprite.x == 30 * n


def test_shared_key_interleaves_steps(monkeypatch):
    project = Project([key_script(block("move", steps=10), block("move", steps=10)),
                       key_script(block("turn", degrees=90))])
    sprite, screen = run_generated(generate(project), monkeypatch)
    it = Interpreter(project)
    it.start(0)
    it.press_key("space", 0)
    it.tick(0)
    screen.keys["space"]()
    assert sprite.x == it.sprite.x == 10
    assert sprite.heading() == it.sprite.direction == 90
    screen.advance()
    it.tick(screen.now)
    assert (sprite.x, sprite.y) == (it.sprite.x, it.sprite.y) == (10, 10)


def test_shared_key_wait_and_restart(monkeypatch):
    project = Project([key_script(block("wait", seconds=0.05), block("move", steps=10)),
                       key_script(block("move", steps=1))])
    sprite, screen = run_generated(generate(project), monkeypatch)
    screen.keys["space"]()
    assert sprite.x == 1
    screen.keys["space"]()
    assert sprite.x == 2
    for _ in range(8):
        if not screen.timers:
            break
        screen.advance()
        if screen.now < 0.05:
            assert sprite.x == 2
    assert sprite.x == 12
    assert not screen.timers


def test_shared_key_loop_allows_other_script(monkeypatch):
    loop = block("repeat", times=3, children=[block("move", steps=5)])
    project = Project([key_script(loop), key_script(block("turn", degrees=90))])
    sprite, screen = run_generated(generate(project), monkeypatch)
    screen.keys["space"]()
    assert (sprite.x, sprite.y) == (5, 0)
    screen.advance()
    screen.advance()
    assert (sprite.x, sprite.y) == (5, 10)


def test_shared_key_empty_iteration_yields(monkeypatch):
    empty = block("if_edge", children=[block("hide")])
    loop = block("repeat", times=2, children=[empty])
    project = Project([key_script(loop, block("move", steps=5)), key_script(block("turn", degrees=90)),
                       key_script()])
    sprite, screen = run_generated(generate(project), monkeypatch)
    screen.keys["space"]()
    assert sprite.heading() == 90
    screen.advance()
    assert sprite.y == 0
    screen.advance()
    assert sprite.y == 5
