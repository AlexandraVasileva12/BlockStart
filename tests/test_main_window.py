import time

import pytest
from PySide6.QtCore import QEventLoop
from PySide6.QtWidgets import QApplication, QMessageBox

from logic.blocks import Block, Project, Script
from ui.main_window import MainWindow


@pytest.fixture
def window(monkeypatch):
    app = QApplication.instance() or QApplication([])
    messages = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: messages.append(a[1:]))
    w = MainWindow()
    w.messages = messages
    w.show()
    w.app = app
    yield w
    w.modified = False
    w.close()


def wait(w, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        w.app.processEvents(QEventLoop.AllEvents, 20)


def start_script(*blocks):
    return Project([Script([Block.create("on_start"), *blocks], 30, 30)])


def test_empty_project_shows_warning(window):
    window.run()
    assert window.messages and "пуст" in window.messages[0][1]
    assert not window.timer.isActive()


def test_run_moves_sprite_and_finishes(window):
    window.set_project(start_script(Block.create("move", steps=50)))
    window.run()
    wait(window, 0.2)
    assert window.project.sprite.x == 50
    assert window.status.text() == "Готово"


def test_bad_param_during_run_stops_with_message(window):
    loop = Block.create("forever")
    loop.children = [Block.create("move", steps=2)]
    window.set_project(start_script(loop))
    window.run()
    wait(window, 0.1)
    item = window.workspace.items[id(loop.children[0])]
    edit = next(part[2].widget() for part in item.parts if part[0] == "param")
    edit.setText("")
    edit.textEdited.emit("")      # ученик стёр число в блоке
    wait(window, 0.2)
    assert not window.timer.isActive()
    assert "шаги" in window.status.text()


@pytest.mark.parametrize("x, y", [(240, 180), (-240, -180), (240, -180), (0, 0)])
def test_speech_bubble_stays_on_stage(window, x, y):
    window.set_project(start_script(Block.create("goto", x=x, y=y),
                                    Block.create("say", text="Я у края сцены!")))
    window.run()
    wait(window, 0.2)
    bubble = window.stage.bubble.sceneBoundingRect()
    assert window.stage.scene().sceneRect().contains(bubble)


def test_code_panel_follows_sprite_after_run(window):
    window.set_project(start_script(Block.create("move", steps=100)))
    window.run()
    wait(window, 0.2)
    assert "sprite.goto(100, 0)" in window.code_view.toPlainText()
    window.reset_sprite()
    assert "sprite.goto(0, 0)" in window.code_view.toPlainText()
