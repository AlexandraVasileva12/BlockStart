"""Палитра блоков по категориям; блоки перетаскиваются в рабочую область."""

from PySide6.QtCore import QMimeData, QPoint, Qt
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QVBoxLayout, QWidget

from logic.blocks import BLOCK_SPECS, CATEGORIES
from ui.style import CATEGORY_COLORS, MIME_BLOCK


class PaletteBlock(QLabel):
    def __init__(self, spec):
        super().__init__(spec.title)
        self.spec = spec
        color = CATEGORY_COLORS[spec.category]
        self.setStyleSheet(
            f"QLabel {{ background: {color}; color: white; font: bold 10pt 'Segoe UI';"
            f" border-radius: 6px; padding: 6px 8px; }}")
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("Перетащите блок в рабочую область")
        self._press = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self._press is None:
            return
        moved = event.position().toPoint() - self._press
        if moved.manhattanLength() < QApplication.startDragDistance():
            return
        mime = QMimeData()
        mime.setData(MIME_BLOCK, self.spec.type.encode())
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self.grab())
        drag.setHotSpot(QPoint(12, self.height() // 2))
        self._press = None
        drag.exec(Qt.CopyAction)


class Palette(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFixedWidth(230)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setSpacing(6)
        for category in CATEGORIES:
            title = QLabel(category)
            title.setStyleSheet(f"font: bold 11pt 'Segoe UI'; color: {CATEGORY_COLORS[category]};"
                                " margin-top: 6px;")
            layout.addWidget(title)
            for spec in BLOCK_SPECS.values():
                if spec.category == category:
                    layout.addWidget(PaletteBlock(spec))
        hint = QLabel("Чтобы удалить блок, перетащите его сюда\nили нажмите на нём правой кнопкой.")
        hint.setStyleSheet("color: #777; font: 9pt 'Segoe UI'; margin-top: 10px;")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addStretch()
        self.setWidget(inner)
