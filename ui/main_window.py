"""Главное окно: палитра, рабочая область и сцена."""

from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from logic.blocks import COLORS, Project
from ui.palette import Palette
from ui.stage import StageView
from ui.workspace import Workspace

APP_NAME = "БлокСтарт"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1300, 820)

        central = QWidget()
        layout = QHBoxLayout(central)

        self.palette = Palette()
        layout.addWidget(self.palette)

        self.workspace_box = QGroupBox("Скрипт")
        workspace_layout = QVBoxLayout(self.workspace_box)
        self.workspace = Workspace()
        self.workspace.palette_widget = self.palette
        workspace_layout.addWidget(self.workspace)
        layout.addWidget(self.workspace_box, stretch=1)

        right = QVBoxLayout()
        buttons = QHBoxLayout()
        self.run_button = QPushButton("▶ Запуск")
        self.stop_button = QPushButton("■ Стоп")
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.stop_button)
        buttons.addStretch()
        right.addLayout(buttons)
        self.stage = StageView()
        right.addWidget(self.stage)
        right.addStretch()
        layout.addLayout(right)

        self.setCentralWidget(central)
        self.set_project(Project())

    def set_project(self, project):
        self.project = project
        self.workspace.set_project(project)
        self.show_sprite()

    def show_sprite(self):
        sprite = self.project.sprite
        self.stage.show_state(sprite, COLORS[sprite.color][1])
