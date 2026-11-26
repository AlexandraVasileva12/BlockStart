import pytest

from logic.blocks import Block, ParamError, Project, Script
from logic.interpreter import Interpreter, ScriptError
from logic.sprite import SpriteState


def make(*blocks, event="on_start", **event_params):
    """Проект из одного скрипта: событие + переданные блоки."""
    head = Block.create(event, **event_params)
    return Project([Script([head, *blocks])])


def block(block_type, children=(), **params):
    b = Block.create(block_type, **params)
    b.children = list(children)
    return b


def run(project, sprite=None):
    it = Interpreter(project, sprite)
    it.start(0)
    it.run_until_idle()
    return it.sprite


def test_move_and_turn():
    s = run(make(block("move", steps=50), block("turn", degrees=90),
                 block("move", steps=30)))
    assert (s.x, s.y, s.direction) == (50, 30, 90)


def test_goto_and_looks():
    s = run(make(block("goto", x=-100, y=40), block("say", text="Привет"),
                 block("set_color", color="blue"), block("hide")))
    assert (s.x, s.y) == (-100, 40)
    assert s.speech == "Привет"
    assert s.color == "blue"
    assert s.visible is False


def test_repeat_runs_body_n_times():
    s = run(make(block("repeat", times=4, children=[block("move", steps=10)])))
    assert s.x == 40


def test_nested_repeat():
    inner = block("repeat", times=3, children=[block("move", steps=1)])
    s = run(make(block("repeat", times=5, children=[inner])))
    assert s.x == 15


def test_square_returns_to_start():
    body = [block("move", steps=100), block("turn", degrees=90)]
    s = run(make(block("repeat", times=4, children=body)))
    assert (s.x, s.y, s.direction) == (0, 0, 0)


def test_sprite_stays_on_stage():
    s = run(make(block("move", steps=1000)))
    assert s.x == 240


def test_if_edge_runs_only_at_edge():
    s = run(make(block("if_edge", children=[block("turn", degrees=180)])))
    assert s.direction == 0
    s = run(make(block("goto", x=240, y=0),
                 block("if_edge", children=[block("turn", degrees=180)])))
    assert s.direction == 180


def test_forever_does_not_block_and_bounces():
    """Скрипт «ходить туда-обратно» работает бесконечно, но каждый tick короткий."""
    body = [block("move", steps=10),
            block("if_edge", children=[block("turn", degrees=180)])]
    it = Interpreter(make(block("forever", children=body)))
    it.start(0)
    xs = []
    for i in range(200):
        it.tick(i * 0.03)
        xs.append(it.sprite.x)
    assert it.busy
    assert max(xs) <= 240
    assert min(xs) < max(xs)
    assert it.sprite.direction in (0, 180)


def test_empty_forever_yields_control():
    it = Interpreter(make(block("forever")))
    it.start(0)
    for i in range(100):
        it.tick(i)  # не должно зависнуть
    assert it.busy


def test_wait_pauses_without_blocking():
    it = Interpreter(make(block("move", steps=10), block("wait", seconds=1),
                          block("move", steps=10)))
    it.start(0)
    it.tick(0.0)          # шагнуть
    it.tick(0.1)          # начать ждать до 1.1
    it.tick(0.5)
    it.tick(1.0)
    assert it.sprite.x == 10
    it.tick(1.2)
    assert it.sprite.x == 20


def test_stop_cancels_scripts():
    it = Interpreter(make(block("forever", children=[block("move", steps=1)])))
    it.start(0)
    it.tick(0)
    it.stop()
    x = it.sprite.x
    it.tick(1)
    assert it.sprite.x == x
    assert not it.busy


def test_key_event_runs_only_after_start():
    project = make(block("move", steps=10), event="on_key", key="right")
    it = Interpreter(project)
    it.press_key("right", 0)
    it.run_until_idle()
    assert it.sprite.x == 0
    it.start(0)
    it.press_key("left", 0)
    it.press_key("right", 0)
    it.run_until_idle()
    assert it.sprite.x == 10


def test_two_scripts_run_in_parallel():
    a = Script([Block.create("on_start"), block("move", steps=10)])
    b = Script([Block.create("on_start"), block("say", text="Иду")])
    s = run(Project([a, b]))
    assert s.x == 10 and s.speech == "Иду"


def test_empty_project_error():
    with pytest.raises(ScriptError, match="пуст"):
        Interpreter(Project()).start(0)


def test_script_without_event_error():
    project = Project([Script([block("move")])])
    with pytest.raises(ScriptError, match="События"):
        Interpreter(project).start(0)


def test_event_inside_script_error():
    project = make(block("move"), Block.create("on_start"))
    with pytest.raises(ScriptError, match="в начало"):
        Interpreter(project).start(0)


def test_bad_param_found_before_start():
    bad = block("repeat", children=[block("move")])
    bad.params["times"] = "много"
    with pytest.raises(ParamError, match="числом"):
        Interpreter(make(bad)).start(0)


def test_start_keeps_sprite_and_clears_speech():
    sprite = SpriteState(x=5, speech="старое")
    s = run(make(block("move", steps=1)), sprite)
    assert s.x == 6 and s.speech == ""
