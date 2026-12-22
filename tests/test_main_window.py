import time

import pytest
from PySide6.QtCore import QEventLoop
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from data.project_file import load_project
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


@pytest.mark.parametrize("save_as", [False, True], ids=["save", "save-as"])
def test_bad_number_keeps_unsaved_changes(window, tmp_path, monkeypatch, save_as):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    move = Block.create("move", steps=80)
    window.set_project(start_script(move), str(old))
    assert window.save()
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: window.messages.append(a[1:]))
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(new), ""))
    save = window.save_as if save_as else window.save
    item = window.workspace.items[id(move)]
    edit = next(part[2].widget() for part in item.parts if part[0] == "param")
    edit.setText("далеко")
    edit.textEdited.emit("далеко")
    assert not save()
    assert window.modified and window.path == str(old)
    assert "шаги" in window.messages[-1][1]
    assert not new.exists()
    assert load_project(old).scripts[0].blocks[1].params["steps"] == 80

    edit.setText("50")
    edit.textEdited.emit("50")
    assert save()
    target = new if save_as else old
    assert not window.modified and window.path == str(target)
    assert load_project(target).scripts[0].blocks[1].params["steps"] == 50


def test_field_text_is_dark_on_white(window):
    """В тёмной теме Windows текст в белом поле блока тоже должен быть тёмным."""
    from PySide6.QtGui import QColor, QPalette
    app = QApplication.instance()
    saved = app.palette()
    dark = QPalette(saved)
    dark.setColor(QPalette.Text, QColor("white"))
    dark.setColor(QPalette.Base, QColor("#202020"))
    app.setPalette(dark)
    move = Block.create("move", steps=42)
    window.set_project(start_script(move))
    item = window.workspace.items[id(move)]
    edit = next(part[2].widget() for part in item.parts if part[0] == "param")
    edit.ensurePolished()
    color = edit.palette().color(QPalette.Text)
    app.setPalette(saved)
    assert color.lightness() < 100
