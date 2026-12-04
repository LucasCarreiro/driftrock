from __future__ import annotations

from dataclasses import dataclass

from .geometry import ZERO, Vec, point_in_polygon, transformed, wrapped_delta
from .rules import ROCK_CLASSES, RockSize

SHIP_HULL = (Vec(0.0, -16.0), Vec(11.0, 12.0), Vec(0.0, 6.0), Vec(-11.0, 12.0))
SHIP_NOSE = 16.0


@dataclass
class Ship:
    position: Vec
    velocity: Vec = ZERO
    heading: float = 0.0
    thrusting: bool = False
    shield: float = 0.0

    @property
    def shielded(self) -> bool:
        return self.shield > 0.0

    def nose(self) -> Vec:
        return self.position + Vec.from_heading(self.heading, SHIP_NOSE)

    def outline(self) -> list[Vec]:
        return transformed(SHIP_HULL, self.heading, self.position)


@dataclass
class Rock:
    position: Vec
    velocity: Vec
    size: RockSize
    outline: tuple[Vec, ...]
    angle: float = 0.0
    spin: float = 0.0

    @property
    def radius(self) -> float:
        return ROCK_CLASSES[self.size].radius

    @property
    def points(self) -> int:
        return ROCK_CLASSES[self.size].points

    def contains(self, point: Vec, width: float, height: float) -> bool:
        offset = wrapped_delta(self.position, point, width, height)
        if offset.length_squared() > self.radius * self.radius:
            return False
        return point_in_polygon(offset.rotated(-self.angle), self.outline)


@dataclass
class Shot:
    position: Vec
    velocity: Vec
    life: float
