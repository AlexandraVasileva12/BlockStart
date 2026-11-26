"""Интерпретатор блоков.

Каждый скрипт превращается в генератор: после каждого действия он
возвращает управление (yield), а блок «ждать» возвращает Wait. Внешний
таймер (в программе — QTimer) вызывает tick() несколько десятков раз
в секунду, поэтому даже «повторять всегда» и «ждать» не подвешивают окно.
"""

from dataclasses import dataclass

from logic.blocks import Project
from logic.sprite import SpriteState


class ScriptError(Exception):
    """Скрипт нельзя запустить: понятное ученику описание причины."""


def _walk(blocks):
    for block in blocks:
        yield block
        yield from _walk(block.children)


@dataclass
class Wait:
    seconds: float


@dataclass
class _Thread:
    script: object
    steps: object        # генератор шагов скрипта
    wake_at: float = 0


class Interpreter:
    def __init__(self, project: Project, sprite: SpriteState | None = None):
        self.project = project
        self.sprite = sprite if sprite is not None else project.sprite
        self.active = False
        self._threads = []

    @property
    def busy(self):
        """Есть ли скрипты, которые ещё выполняются."""
        return bool(self._threads)

    def check(self):
        """Проверяет проект перед запуском, ошибки — ScriptError или ParamError."""
        if not any(s.blocks for s in self.project.scripts):
            raise ScriptError("Скрипт пуст. Перетащите в рабочую область блок "
                              "«при запуске» и прицепите к нему действия.")
        scripts = self.project.runnable_scripts()
        if not scripts:
            raise ScriptError("Ни один скрипт не начинается с блока из категории "
                              "«События». Поставьте сверху «при запуске» или "
                              "«при нажатии клавиши».")
        for script in scripts:
            for block in script.blocks:
                block.validate()
            for block in _walk(script.body):
                if block.spec.is_event:
                    raise ScriptError(f"Блок «{block.spec.title}» ставится только "
                                      f"в начало скрипта.")

    def start(self, now):
        self.check()
        self.stop()
        self.active = True
        self.sprite.speech = ""
        for script in self.project.runnable_scripts():
            if script.event.type == "on_start":
                self._launch(script, now)

    def stop(self):
        self.active = False
        self._threads.clear()

    def press_key(self, key, now):
        """Запускает скрипты «при нажатии клавиши», пока программа активна."""
        if not self.active:
            return
        for script in self.project.runnable_scripts():
            event = script.event
            if event.type == "on_key" and event.params["key"] == key:
                self._launch(script, now)

    def tick(self, now):
        """Выполняет по одному шагу в каждом скрипте, который не ждёт."""
        for thread in list(self._threads):
            if now < thread.wake_at:
                continue
            try:
                result = next(thread.steps)
            except StopIteration:
                self._threads.remove(thread)
                continue
            if isinstance(result, Wait):
                thread.wake_at = now + result.seconds

    def run_until_idle(self, max_ticks=10_000, dt=0.0):
        """Прогон без таймера: для тестов и проверки коротких скриптов."""
        now = 0.0
        for _ in range(max_ticks):
            if not self._threads:
                return now
            self.tick(now)
            now += dt
        return now

    def _launch(self, script, now):
        # повторное нажатие клавиши перезапускает уже идущий скрипт
        self._threads = [t for t in self._threads if t.script is not script]
        self._threads.append(_Thread(script, self._run(script.body), now))

    def _run(self, blocks):
        for block in blocks:
            yield from self._run_block(block)

    def _run_body_once(self, block):
        """Тело цикла; если в нём не было ни одного шага, всё равно отдаём ход."""
        stepped = False
        for result in self._run(block.children):
            stepped = True
            yield result
        if not stepped:
            yield None

    def _run_block(self, block):
        s, p = self.sprite, block.params
        match block.type:
            case "move":
                s.move(p["steps"])
            case "turn":
                s.turn(p["degrees"])
            case "goto":
                s.goto(p["x"], p["y"])
            case "say":
                s.speech = p["text"]
            case "show":
                s.visible = True
            case "hide":
                s.visible = False
            case "set_color":
                s.color = p["color"]
            case "wait":
                yield Wait(p["seconds"])
                return
            case "repeat":
                for _ in range(p["times"]):
                    yield from self._run_body_once(block)
                return
            case "forever":
                while True:
                    yield from self._run_body_once(block)
            case "if_edge":
                if s.touching_edge():
                    yield from self._run(block.children)
                return
            case _:
                raise ScriptError(f"Блок «{block.type}» нельзя выполнить.")
        yield None
