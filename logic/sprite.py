"""Состояние спрайта на сцене."""

import math
from dataclasses import dataclass

HALF_WIDTH = 240
HALF_HEIGHT = 180
SPRITE_RADIUS = 18


@dataclass
class SpriteState:
    """Координаты как в школьной геометрии: центр сцены (0, 0), ось Y вверх.

    direction — угол в градусах: 0 — вправо, 90 — вверх.
    """
    x: float = 0
    y: float = 0
    direction: float = 0
    visible: bool = True
    color: str = "orange"
    speech: str = ""

    def move(self, steps):
        rad = math.radians(self.direction)
        self.x += steps * math.cos(rad)
        self.y += steps * math.sin(rad)
        self._keep_on_stage()

    def turn(self, degrees):
        self.direction = (self.direction + degrees) % 360

    def goto(self, x, y):
        self.x, self.y = x, y
        self._keep_on_stage()

    def touching_edge(self):
        return (abs(self.x) + SPRITE_RADIUS >= HALF_WIDTH
                or abs(self.y) + SPRITE_RADIUS >= HALF_HEIGHT)

    def _keep_on_stage(self):
        # спрайт не уходит за сцену целиком, его центр остаётся на краю
        self.x = max(-HALF_WIDTH, min(HALF_WIDTH, self.x))
        self.y = max(-HALF_HEIGHT, min(HALF_HEIGHT, self.y))
        # убираем «хвосты» вроде 9.999999 после sin и cos
        self.x = round(self.x, 6)
        self.y = round(self.y, 6)
