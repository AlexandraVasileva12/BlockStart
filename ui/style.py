"""Общие цвета и шрифты интерфейса."""

from PySide6.QtGui import QFont

CATEGORY_COLORS = {
    "События": "#d9822b",
    "Движение": "#3b82c4",
    "Внешность": "#8a5cc2",
    "Управление": "#2e9e6a",
}

MIME_BLOCK = "application/x-blockstart-block"


def block_font():
    font = QFont("Segoe UI", 10)
    font.setBold(True)
    return font


def code_font():
    font = QFont("Consolas", 10)
    font.setStyleHint(QFont.Monospace)
    return font
