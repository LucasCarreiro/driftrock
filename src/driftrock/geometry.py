from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Iterable, Sequence


@dataclass(frozen=True, slots=True)
class Vec:
    x: float = 0.0
    y: float = 0.0

    def __add__(self, other: Vec) -> Vec:
        return Vec(self.x + other.x, self.y + other.y)

    def __sub__(self, other: Vec) -> Vec:
        return Vec(self.x - other.x, self.y - other.y)

    def __mul__(self, factor: float) -> Vec:
        return Vec(self.x * factor, self.y * factor)

    def __rmul__(self, factor: float) -> Vec:
        return Vec(self.x * factor, self.y * factor)

    def __truediv__(self, divisor: float) -> Vec:
        return Vec(self.x / divisor, self.y / divisor)

    def __neg__(self) -> Vec:
        return Vec(-self.x, -self.y)

    def dot(self, other: Vec) -> float:
        return self.x * other.x + self.y * other.y

    def length(self) -> float:
        return math.hypot(self.x, self.y)

    def length_squared(self) -> float:
        return self.x * self.x + self.y * self.y

    def normalized(self) -> Vec:
        size = self.length()
        if size == 0:
            return Vec(0.0, 0.0)
        return Vec(self.x / size, self.y / size)

    def clamped(self, limit: float) -> Vec:
        size = self.length()
        if size <= limit or size == 0:
            return self
        return self * (limit / size)

    def rotated(self, degrees: float) -> Vec:
        radians = math.radians(degrees)
        cos, sin = math.cos(radians), math.sin(radians)
        return Vec(self.x * cos - self.y * sin, self.x * sin + self.y * cos)

    def heading(self) -> float:
        return math.degrees(math.atan2(self.x, -self.y)) % 360.0

    def as_tuple(self) -> tuple[float, float]:
        return (self.x, self.y)

    @classmethod
    def from_heading(cls, degrees: float, length: float = 1.0) -> Vec:
        radians = math.radians(degrees)
        return cls(math.sin(radians) * length, -math.cos(radians) * length)


ZERO = Vec(0.0, 0.0)


def wrap(point: Vec, width: float, height: float) -> Vec:
    return Vec(point.x % width, point.y % height)


def wrapped_delta(origin: Vec, target: Vec, width: float, height: float) -> Vec:
    dx = (target.x - origin.x + width / 2) % width - width / 2
    dy = (target.y - origin.y + height / 2) % height - height / 2
    return Vec(dx, dy)


def wrapped_distance(a: Vec, b: Vec, width: float, height: float) -> float:
    return wrapped_delta(a, b, width, height).length()


def turn_towards(current: float, target: float) -> float:
    return (target - current + 180.0) % 360.0 - 180.0


def point_in_polygon(point: Vec, corners: Sequence[Vec]) -> bool:
    count = len(corners)
    if count < 3:
        return False
    inside = False
    previous = corners[-1]
    for current in corners:
        if (current.y > point.y) != (previous.y > point.y):
            crossing = (previous.x - current.x) * (point.y - current.y) / (previous.y - current.y) + current.x
            if point.x < crossing:
                inside = not inside
        previous = current
    return inside


def jagged_outline(
    rng: random.Random, radius: float, corners: int = 11, roughness: float = 0.35
) -> tuple[Vec, ...]:
    if corners < 3:
        raise ValueError("an outline needs at least 3 corners")
    if not 0.0 <= roughness < 1.0:
        raise ValueError("roughness must be at least 0 and below 1")
    if radius <= 0:
        raise ValueError("radius must be positive")
    step = 360.0 / corners
    shape = []
    for index in range(corners):
        angle = index * step + rng.uniform(-0.3, 0.3) * step
        reach = radius * rng.uniform(1.0 - roughness, 1.0)
        shape.append(Vec.from_heading(angle, reach))
    return tuple(shape)


def regular_outline(radius: float, corners: int) -> tuple[Vec, ...]:
    if corners < 3:
        raise ValueError("an outline needs at least 3 corners")
    return tuple(Vec.from_heading(index * 360.0 / corners, radius) for index in range(corners))


def transformed(shape: Iterable[Vec], angle: float, offset: Vec) -> list[Vec]:
    return [offset + corner.rotated(angle) for corner in shape]


def extent(shape: Iterable[Vec]) -> float:
    return max((corner.length() for corner in shape), default=0.0)


def ghost_offsets(position: Vec, reach: float, width: float, height: float) -> list[Vec]:
    columns = [0.0]
    if position.x < reach:
        columns.append(width)
    if position.x > width - reach:
        columns.append(-width)
    rows = [0.0]
    if position.y < reach:
        rows.append(height)
    if position.y > height - reach:
        rows.append(-height)
    return [Vec(dx, dy) for dx in columns for dy in rows]
