"""Блок в рабочей области: рисование, поля параметров, перетаскивание."""

import re

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainterPath, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QGraphicsObject,
    QGraphicsProxyWidget,
    QLineEdit,
    QMenu,
)

from logic.blocks import COLORS, KEYS, ParamError, parse_param
from ui.style import CATEGORY_COLORS, block_font

HEADER_H = 34
INDENT = 18
FOOT_H = 14
EMPTY_BODY_H = 22
PAD = 8
GAP = 5
MIN_W = 90

# цвет текста задаём явно: в тёмной теме Windows он иначе светлый на белом фоне
FIELD_STYLE = ("QLineEdit { background: white; color: black; border: 1px solid #888;"
               " border-radius: 9px; padding: 0 4px; font: 10pt 'Segoe UI'; }")
FIELD_FONT = QFont("Segoe UI", 10)
FIELD_ERROR_STYLE = FIELD_STYLE.replace("background: white", "background: #ffb3b3")


def _format(value):
    return f"{value:g}" if isinstance(value, float) else str(value)


class BlockItem(QGraphicsObject):
    def __init__(self, block, workspace):
        super().__init__()
        self.block = block
        self.ws = workspace
        self.body_h = 0
        self.header_w = MIN_W
        self.font = block_font()
        self.color = QColor(CATEGORY_COLORS[block.spec.category])
        # части надписи: ("text", строка) или ("param", ParamSpec, proxy)
        self.parts = []
        params = {p.name: p for p in block.spec.params}
        for piece in re.split(r"(\{\w+\})", block.spec.text):
            if not piece.strip():
                continue
            if piece.startswith("{"):
                param = params[piece[1:-1]]
                proxy = QGraphicsProxyWidget(self)
                proxy.setWidget(self._make_editor(param))
                self.parts.append(("param", param, proxy))
            else:
                self.parts.append(("text", piece.strip()))
        self.layout_header()

    # ----- поля параметров -----

    def _make_editor(self, param):
        value = self.block.params.get(param.name, param.default)
        if param.kind in ("color", "key"):
            box = QComboBox()
            items = {k: v[0] for k, v in COLORS.items()} if param.kind == "color" else KEYS
            for key, label in items.items():
                box.addItem(label, key)
            box.setCurrentIndex(max(0, box.findData(value)))
            box.currentIndexChanged.connect(
                lambda _, b=box, p=param: self._on_edit(p, b.currentData(), b))
            return box
        edit = QLineEdit(_format(value))
        edit.setStyleSheet(FIELD_STYLE)
        edit.setFixedHeight(22)
        self._fit(edit)
        edit.textEdited.connect(lambda text, e=edit, p=param: self._on_edit(p, text, e))
        return edit

    def _fit(self, edit):
        width = QFontMetrics(FIELD_FONT).horizontalAdvance(edit.text() or " ") + 24
        edit.setFixedWidth(max(34, min(width, 300)))

    def _on_edit(self, param, raw, widget):
        try:
            self.block.params[param.name] = parse_param(self.block.spec, param, raw)
            error = ""
        except ParamError as err:
            # неверное значение храним как есть, ошибку покажем при запуске
            self.block.params[param.name] = raw
            error = str(err)
        if isinstance(widget, QLineEdit):
            widget.setStyleSheet(FIELD_ERROR_STYLE if error else FIELD_STYLE)
            widget.setToolTip(error)
            self._fit(widget)
        self.ws.on_params_changed()

    # ----- размеры и рисование -----

    def layout_header(self):
        self.prepareGeometryChange()
        fm = QFontMetrics(self.font)
        x = PAD
        self.text_pos = []
        for part in self.parts:
            if part[0] == "text":
                self.text_pos.append((x, part[1]))
                x += fm.horizontalAdvance(part[1]) + GAP
            else:
                proxy = part[2]
                size = proxy.widget().sizeHint() if isinstance(proxy.widget(), QComboBox) \
                    else proxy.widget().size()
                proxy.widget().resize(size)
                proxy.setPos(x, (HEADER_H - size.height()) / 2)
                x += size.width() + GAP
        self.header_w = max(x - GAP + PAD, MIN_W)

    def height(self):
        if self.block.spec.has_body:
            return HEADER_H + self.body_h + FOOT_H
        return HEADER_H

    def boundingRect(self):
        return QRectF(0, 0, self.header_w, self.height()).adjusted(-1, -1, 1, 1)

    def shape(self):
        return self._path()

    def _path(self):
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, self.header_w, HEADER_H), 6, 6)
        if self.block.spec.has_body:
            path.addRect(QRectF(0, HEADER_H - 6, INDENT, self.body_h + 12))
            path.addRoundedRect(QRectF(0, HEADER_H + self.body_h, self.header_w, FOOT_H), 6, 6)
        return path.simplified()

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setPen(QPen(self.color.darker(130), 1.5))
        painter.setBrush(self.color)
        painter.drawPath(self._path())
        painter.setPen(Qt.white)
        painter.setFont(self.font)
        for x, text in self.text_pos:
            painter.drawText(QRectF(x, 0, 400, HEADER_H),
                             Qt.AlignLeft | Qt.AlignVCenter, text)

    # ----- мышь -----

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.ws.start_drag(self, event.scenePos())
            event.accept()
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        self.ws.drag_move(event.scenePos())

    def mouseReleaseEvent(self, event):
        self.ws.end_drag()

    def contextMenuEvent(self, event):
        menu = QMenu()
        action = menu.addAction("Удалить блок")
        if menu.exec(event.screenPos()) is action:
            self.ws.delete_block(self.block)
