"""Главное окно: палитра, рабочая область, сцена и панель кода."""

import time
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from data.project_file import FILE_FILTER, ProjectFileError, load_project, save_project
from logic.blocks import COLORS, KEYS, ParamError, Project
from logic.codegen import generate
from logic.interpreter import Interpreter, ScriptError
from ui.palette import Palette
from ui.stage import StageView
from ui.style import code_font
from ui.workspace import Workspace

APP_NAME = "БлокСтарт"
TICK_MS = 30   # примерно 33 кадра в секунду
EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples"

# Клавиши Qt -> имена клавиш в блоке «при нажатии клавиши».
QT_KEYS = {"space": Qt.Key_Space, "left": Qt.Key_Left, "right": Qt.Key_Right,
           "up": Qt.Key_Up, "down": Qt.Key_Down}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1300, 820)
        self.interpreter = None
        self.path = None
        self.modified = False
        self.timer = QTimer(self)
        self.timer.setInterval(TICK_MS)
        self.timer.timeout.connect(self.tick)

        central = QWidget()
        layout = QHBoxLayout(central)

        self.palette = Palette()
        layout.addWidget(self.palette)

        workspace_box = QGroupBox("Скрипт")
        workspace_layout = QVBoxLayout(workspace_box)
        self.workspace = Workspace()
        self.workspace.palette_widget = self.palette
        self.workspace.changed.connect(self.on_blocks_changed)
        workspace_layout.addWidget(self.workspace)
        layout.addWidget(workspace_box, stretch=1)

        layout.addLayout(self._build_right_panel())
        self.setCentralWidget(central)
        self._add_key_shortcuts()
        self._build_menu()
        self.set_project(Project())

    def _build_right_panel(self):
        right = QVBoxLayout()
        buttons = QHBoxLayout()
        self.run_button = QPushButton("▶ Запуск")
        self.stop_button = QPushButton("■ Стоп")
        self.reset_button = QPushButton("В центр")
        self.reset_button.setToolTip("Остановить скрипт и вернуть спрайт в центр сцены")
        self.run_button.clicked.connect(self.run)
        self.stop_button.clicked.connect(self.stop)
        self.reset_button.clicked.connect(self.reset_sprite)
        for button in (self.run_button, self.stop_button, self.reset_button):
            button.setFocusPolicy(Qt.NoFocus)   # чтобы пробел не нажимал кнопку
            buttons.addWidget(button)
        buttons.addStretch()
        right.addLayout(buttons)
        self.status = QLabel()
        self.status.setMinimumWidth(200)
        self.status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.statusBar().addPermanentWidget(self.status)

        self.stage = StageView()
        right.addWidget(self.stage)

        code_head = QHBoxLayout()
        code_head.addWidget(QLabel("<b>Код Python</b>"))
        code_head.addStretch()
        copy_button = QPushButton("Копировать")
        copy_button.setFocusPolicy(Qt.NoFocus)
        copy_button.clicked.connect(
            lambda: QApplication.clipboard().setText(self.code_view.toPlainText()))
        code_head.addWidget(copy_button)
        right.addLayout(code_head)

        self.code_view = QPlainTextEdit()
        self.code_view.setReadOnly(True)
        self.code_view.setFont(code_font())
        self.code_view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.code_view.setFixedWidth(self.stage.width())
        right.addWidget(self.code_view, stretch=1)
        return right

    def _add_key_shortcuts(self):
        keys = dict(QT_KEYS)
        keys.update({ch: getattr(Qt, f"Key_{ch.upper()}") for ch in KEYS if len(ch) == 1})
        for name, qt_key in keys.items():
            shortcut = QShortcut(QKeySequence(qt_key), self)
            shortcut.activated.connect(lambda n=name: self.on_key(n))

    def _build_menu(self):
        menu = self.menuBar().addMenu("Файл")
        menu.addAction("Новый проект", QKeySequence.New, self.new_project)
        menu.addAction("Открыть…", QKeySequence.Open, self.open_project)
        menu.addAction("Сохранить", QKeySequence.Save, self.save)
        menu.addAction("Сохранить как…", QKeySequence("Ctrl+Shift+S"), self.save_as)
        examples = menu.addMenu("Примеры")
        for path in sorted(EXAMPLES_DIR.glob("*.json")):
            examples.addAction(path.stem, lambda p=path: self.open_project(p, example=True))
        menu.addSeparator()
        menu.addAction("Выход", self.close)

    # ----- проект и файлы -----

    def set_project(self, project, path=None, title=None):
        self.stop(keep_status=True)
        self.status.setText("")
        self.project = project
        self.path = path
        self.untitled = title or "Новый проект"
        self.workspace.set_project(project)
        self.show_sprite()
        self.update_code()
        self.set_modified(False)

    def set_modified(self, value):
        self.modified = value
        name = Path(self.path).name if self.path else self.untitled
        self.setWindowTitle(f"{name}{'*' if value else ''} — {APP_NAME}")

    def on_blocks_changed(self, structure):
        if self.timer.isActive():
            if structure:
                # переставлять блоки во время выполнения нельзя: останавливаем
                self.stop()
            else:
                # числа можно менять на ходу, но неверное значение остановит скрипт
                try:
                    self.interpreter.check()
                except (ScriptError, ParamError) as err:
                    self.stop(keep_status=True)
                    self.status.setText(f"Остановлено: {err}")
        self.update_code()
        self.set_modified(True)

    def maybe_save(self):
        """Спрашивает о несохранённых изменениях. False — пользователь передумал."""
        if not self.modified:
            return True
        answer = QMessageBox.question(
            self, APP_NAME, "Сохранить изменения в проекте?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if answer == QMessageBox.Save:
            return self.save()
        return answer == QMessageBox.Discard

    def new_project(self):
        if self.maybe_save():
            self.set_project(Project())

    def open_project(self, path=None, example=False):
        if not self.maybe_save():
            return
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, "Открыть проект", "", FILE_FILTER)
            if not path:
                return
        try:
            project = load_project(path)
        except ProjectFileError as err:
            QMessageBox.critical(self, "Не удалось открыть проект",
                                 f"{Path(path).name}\n\n{err}")
            return
        # пример открываем как новый проект, чтобы случайно не перезаписать его
        if example:
            self.set_project(project, title=f"{Path(path).stem} (пример)")
        else:
            self.set_project(project, str(path))

    def _save_to(self, path):
        try:
            save_project(self.project, path)
        except ProjectFileError as err:
            QMessageBox.critical(self, "Не удалось сохранить проект", str(err))
            return False
        self.path = path
        self.set_modified(False)
        return True

    def save(self):
        if self.path is None:
            return self.save_as()
        return self._save_to(self.path)

    def save_as(self):
        path, _ = QFileDialog.getSaveFileName(self, "Сохранить проект", "проект.json", FILE_FILTER)
        if not path:
            return False
        if not path.lower().endswith(".json"):
            path += ".json"
        return self._save_to(path)

    def closeEvent(self, event):
        if self.maybe_save():
            self.stop()
            event.accept()
        else:
            event.ignore()

    def update_code(self):
        self.code_view.setPlainText(generate(self.project))

    def show_sprite(self):
        sprite = self.project.sprite
        self.stage.show_state(sprite, COLORS[sprite.color][1])

    # ----- запуск -----

    def run(self):
        self.stop()
        self.interpreter = Interpreter(self.project)
        try:
            self.interpreter.start(time.monotonic())
        except (ScriptError, ParamError) as err:
            self.interpreter = None
            QMessageBox.warning(self, "Скрипт не запущен", str(err))
            return
        self.timer.start()
        self.status.setText("Выполняется")
        self.tick()

    def tick(self):
        if self.interpreter is None:
            return
        self.interpreter.tick(time.monotonic())
        self.show_sprite()
        if not self.interpreter.busy:
            waits_keys = any(s.event.type == "on_key"
                             for s in self.project.runnable_scripts())
            self.status.setText("Ждёт нажатия клавиш" if waits_keys else "Готово")
            if not waits_keys:
                self.stop(keep_status=True)

    def stop(self, keep_status=False):
        self.timer.stop()
        if self.interpreter is not None:
            self.interpreter.stop()
            self.interpreter = None
        if not keep_status:
            self.status.setText("Остановлено")
        # спрайт мог переместиться, а код начинается с его положения
        if hasattr(self, "project"):
            self.update_code()

    def on_key(self, name):
        if self.interpreter is not None and self.interpreter.active:
            self.interpreter.press_key(name, time.monotonic())
            self.status.setText("Выполняется")

    def reset_sprite(self):
        self.stop()
        s = self.project.sprite
        s.x = s.y = s.direction = 0
        s.visible, s.speech = True, ""
        self.show_sprite()
        self.update_code()
