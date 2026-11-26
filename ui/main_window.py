"""Главное окно: палитра, рабочая область и сцена."""

from PySide6.QtWidgets import (
    QGraphicsScene,
    QGraphicsView,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from logic.blocks import COLORS, Project
from ui.stage import StageView

APP_NAME = "БлокСтарт"


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1280, 720)

        central = QWidget()
        layout = QHBoxLayout(central)

        self.palette_box = QGroupBox("Блоки")
        self.palette_box.setFixedWidth(220)
        palette_layout = QVBoxLayout(self.palette_box)
        palette_layout.addWidget(QLabel("Палитра блоков"))
        palette_layout.addStretch()
        layout.addWidget(self.palette_box)

        self.workspace_box = QGroupBox("Скрипт")
        workspace_layout = QVBoxLayout(self.workspace_box)
        self.workspace = QGraphicsView(QGraphicsScene(self))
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
        self.project = Project()
        self.stage.show_state(self.project.sprite, COLORS[self.project.sprite.color][1])
        right.addWidget(self.stage)
        right.addStretch()
        layout.addLayout(right)

        self.setCentralWidget(central)
