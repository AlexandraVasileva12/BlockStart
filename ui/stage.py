"""Сцена 480×360 со спрайтом."""

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

STAGE_WIDTH = 480
STAGE_HEIGHT = 360


class SpriteItem(QGraphicsPolygonItem):
    """Спрайт в виде стрелки: острый конец показывает направление."""

    def __init__(self):
        shape = QPolygonF([
            QPointF(22, 0), QPointF(-14, -16), QPointF(-6, 0), QPointF(-14, 16),
        ])
        super().__init__(shape)
        self.setPen(QPen(QColor("#333333"), 2))
        self.set_color("#ff8c1a")

    def set_color(self, hex_color):
        self.setBrush(QBrush(QColor(hex_color)))


class StageView(QGraphicsView):
    """Сцена. Координаты как у ученика: центр (0, 0), ось Y вверх."""

    def __init__(self, parent=None):
        self._scene = QGraphicsScene(-STAGE_WIDTH / 2, -STAGE_HEIGHT / 2,
                                     STAGE_WIDTH, STAGE_HEIGHT)
        super().__init__(self._scene, parent)
        self.setRenderHint(QPainter.Antialiasing)
        self.setFixedSize(STAGE_WIDTH + 4, STAGE_HEIGHT + 4)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        border = QGraphicsRectItem(self._scene.sceneRect())
        border.setBrush(QBrush(QColor("white")))
        border.setPen(QPen(QColor("#9e9e9e")))
        self._scene.addItem(border)

        self.sprite = SpriteItem()
        self._scene.addItem(self.sprite)

        self.bubble = QGraphicsSimpleTextItem()
        self.bubble.setFont(QFont("Arial", 11))
        self._scene.addItem(self.bubble)

    def show_state(self, state, hex_color=None):
        """Перерисовывает спрайт по состоянию SpriteState."""
        self.sprite.setPos(state.x, -state.y)
        # на экране Y направлен вниз, поэтому угол берём с минусом
        self.sprite.setRotation(-state.direction)
        self.sprite.setVisible(state.visible)
        if hex_color:
            self.sprite.set_color(hex_color)
        self.bubble.setText(state.speech)
        self.bubble.setVisible(state.visible and bool(state.speech))
        # реплика справа сверху от спрайта, но не выходит за края сцены
        size = self.bubble.boundingRect()
        x = min(state.x + 18, STAGE_WIDTH / 2 - size.width())
        y = max(-state.y - 42, -STAGE_HEIGHT / 2)
        self.bubble.setPos(max(x, -STAGE_WIDTH / 2), min(y, STAGE_HEIGHT / 2 - size.height()))
