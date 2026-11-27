"""Главное окно: палитра, рабочая область, сцена и панель кода."""

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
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

from logic.blocks import COLORS, KEYS, ParamError, Project
from logic.codegen import generate
from logic.interpreter import Interpreter, ScriptError
from ui.palette import Palette
from ui.stage import StageView
from ui.style import code_font
from ui.workspace import Workspace

APP_NAME = "БлокСтарт"
TICK_MS = 30   # примерно 33 кадра в секунду

# Клавиши Qt -> имена клавиш в блоке «при нажатии клавиши».
QT_KEYS = {"space": Qt.Key_Space, "left": Qt.Key_Left, "right": Qt.Key_Right,
           "up": Qt.Key_Up, "down": Qt.Key_Down}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1300, 820)
        self.interpreter = None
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
        self.status = QLabel()
        buttons.addWidget(self.status)
        right.addLayout(buttons)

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

    # ----- проект -----

    def set_project(self, project):
        self.stop()
        self.project = project
        self.workspace.set_project(project)
        self.show_sprite()
        self.update_code()

    def on_blocks_changed(self, structure):
        # пока скрипт выполняется, менять его нельзя: останавливаем
        if structure and self.timer.isActive():
            self.stop()
        self.update_code()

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
            self.status.setText("Остановлено" if hasattr(self, "project") else "")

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
