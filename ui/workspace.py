"""Рабочая область: скрипты из блоков, перетаскивание и сцепление."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsScene, QGraphicsView

from logic.blocks import Block, Project, Script
from ui.block_item import HEADER_H, INDENT, EMPTY_BODY_H, BlockItem
from ui.style import MIME_BLOCK

SNAP_DISTANCE = 30


class Workspace(QGraphicsView):
    # structure=True — блоки добавлены, удалены или переставлены
    changed = Signal(bool)

    def __init__(self, parent=None):
        self._scene = QGraphicsScene(0, 0, 800, 600)
        super().__init__(self._scene, parent)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setResizeAnchor(QGraphicsView.NoAnchor)
        self.setRenderHint(QPainter.Antialiasing)
        self.setAcceptDrops(True)
        self.setBackgroundBrush(QColor("#f7f7f2"))
        self.project = Project()
        self.palette_widget = None      # сюда бросают блоки для удаления
        self.items = {}                 # id(блок) -> BlockItem
        self.drag_script = None
        self.drag_offset = QPointF()
        self.hint = QGraphicsRectItem(0, 0, 120, 5)
        self.hint.setBrush(QBrush(QColor("#333333")))
        self.hint.setPen(QPen(Qt.NoPen))
        self.hint.setZValue(100)
        self.hint.hide()
        self._scene.addItem(self.hint)

    def set_project(self, project):
        for item in self.items.values():
            self._scene.removeItem(item)
        self.items.clear()
        self.project = project
        self.sync()
        self.scroll_to_start()

    def scroll_to_start(self):
        self.horizontalScrollBar().setValue(0)
        self.verticalScrollBar().setValue(0)

    def showEvent(self, event):
        super().showEvent(event)
        self.scroll_to_start()

    # ----- раскладка блоков по модели -----

    def item_for(self, block):
        item = self.items.get(id(block))
        if item is None or item.block is not block:
            item = BlockItem(block, self)
            self.items[id(block)] = item
            self._scene.addItem(item)
        return item

    def sync(self):
        """Расставляет элементы сцены так, как лежат блоки в модели."""
        self._alive = set()
        for script in self.project.scripts:
            self._layout(script.blocks, None, QPointF(script.x, script.y))
            if script.blocks:
                root = self.items[id(script.blocks[0])]
                root.setZValue(10 if script is self.drag_script else 0)
        for key in list(self.items):
            if key not in self._alive:
                item = self.items.pop(key)
                item.setParentItem(None)
                self._scene.removeItem(item)
        if self.drag_script is None:
            # сцена начинается в (0, 0) и растёт вслед за блоками
            used = self._scene.itemsBoundingRect().adjusted(0, 0, 300, 300)
            self._scene.setSceneRect(QRectF(0, 0, max(used.right(), 800),
                                            max(used.bottom(), 600)))

    def _layout(self, blocks, parent, pos):
        """Блок цепляется к предыдущему как дочерний элемент,
        поэтому при перетаскивании блоки под ним едут вместе с ним."""
        prev, total = None, 0
        for block in blocks:
            item = self.item_for(block)
            self._alive.add(id(block))
            if block.spec.has_body:
                inner = self._layout(block.children, item, QPointF(INDENT, HEADER_H))
                item.body_h = max(inner, EMPTY_BODY_H)
            item.layout_header()
            if prev is None:
                item.setParentItem(parent)
                item.setPos(pos)
            else:
                item.setParentItem(prev)
                item.setPos(0, prev.height())
            item.update()
            prev = item
            total += item.height()
        return total

    def stack_height(self, blocks):
        return sum(self.items[id(b)].height() for b in blocks)

    # ----- перетаскивание блоков внутри области -----

    def start_drag(self, item, scene_pos):
        top_left = item.scenePos()
        self.drag_script = self.project.detach(item.block, top_left.x(), top_left.y())
        self.drag_offset = scene_pos - top_left
        self.sync()

    def drag_move(self, scene_pos):
        if self.drag_script is None:
            return
        p = scene_pos - self.drag_offset
        self.drag_script.x, self.drag_script.y = p.x(), p.y()
        self.items[id(self.drag_script.blocks[0])].setPos(p)
        self._show_hint(self._find_target(self.drag_script))

    def end_drag(self):
        script = self.drag_script
        if script is None:
            return
        self.hint.hide()
        if self._over_palette():
            self.project.scripts.remove(script)
        else:
            script.x, script.y = max(script.x, 0), max(script.y, 0)
            self._snap(script)
        self.drag_script = None
        self.sync()
        self.changed.emit(True)

    def _over_palette(self):
        if self.palette_widget is None:
            return False
        local = self.palette_widget.mapFromGlobal(QCursor.pos())
        return self.palette_widget.rect().contains(local)

    def _snap(self, script):
        target = self._find_target(script)
        if target is None:
            return
        blocks, index, owner, _ = target
        if owner is not None:
            # подставили сверху: скрипт растёт вверх от места, где был
            owner.y -= self.stack_height(script.blocks)
        self.project.attach(script, blocks, index)

    def _candidates(self, dragged):
        """Все места, куда можно прицепить скрипт: (точка, список, индекс, скрипт)."""
        result = []

        def walk(blocks):
            for i, block in enumerate(blocks):
                item = self.items[id(block)]
                pos = item.scenePos()
                result.append((pos + QPointF(0, item.height()), blocks, i + 1, None))
                if block.spec.has_body:
                    result.append((pos + QPointF(INDENT, HEADER_H), block.children, 0, None))
                    walk(block.children)

        drag_h = self.stack_height(dragged.blocks)
        for script in self.project.scripts:
            if script is dragged or not script.blocks:
                continue
            top = self.items[id(script.blocks[0])].scenePos()
            result.append((top - QPointF(0, drag_h), script.blocks, 0, script))
            walk(script.blocks)
        return result

    def _find_target(self, dragged):
        start = QPointF(dragged.x, dragged.y)
        best, best_d = None, SNAP_DISTANCE
        for point, blocks, index, owner in self._candidates(dragged):
            if not self.project.can_attach(dragged, blocks, index):
                continue
            d = math.dist((point.x(), point.y()), (start.x(), start.y()))
            if d < best_d:
                best, best_d = (blocks, index, owner, point), d
        return best

    def _show_hint(self, target):
        if target is None:
            self.hint.hide()
            return
        point = target[3]
        if target[2] is not None:   # вставка сверху — черта у верхнего края скрипта
            point = point + QPointF(0, self.stack_height(self.drag_script.blocks))
        self.hint.setPos(point - QPointF(0, 2))
        self.hint.show()

    # ----- удаление и правка -----

    def delete_block(self, block):
        self.project.remove_block(block)
        self.sync()
        self.changed.emit(True)

    def on_params_changed(self):
        self.sync()
        self.changed.emit(False)

    # ----- блоки из палитры -----

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME_BLOCK):
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        if event.mimeData().hasFormat(MIME_BLOCK):
            event.acceptProposedAction()

    def dropEvent(self, event):
        block_type = bytes(event.mimeData().data(MIME_BLOCK)).decode()
        pos = self.mapToScene(event.position().toPoint()) - QPointF(12, HEADER_H / 2)
        script = Script([Block.create(block_type)], max(pos.x(), 0), max(pos.y(), 0))
        self.project.scripts.append(script)
        self.sync()
        self._snap(script)
        self.sync()
        event.acceptProposedAction()
        self.changed.emit(True)
