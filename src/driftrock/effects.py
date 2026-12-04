from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Iterable

from .entities import SHIP_HULL
from .geometry import ZERO, Vec, wrap
from .rules import RockSize
from .world import Event, EventKind

SPARKS_PER_ROCK = {RockSize.LARGE: 18, RockSize.MEDIUM: 12, RockSize.SMALL: 7}
SHAKE_TIME = 0.45
SHAKE_REACH = 6.0


@dataclass
class Spark:
    position: Vec
    velocity: Vec
    life: float
    span: float

    @property
    def glow(self) -> float:
        return max(0.0, min(1.0, self.life / self.span))


@dataclass
class Shard:
    position: Vec
    velocity: Vec
    half: Vec
    angle: float
    spin: float
    life: float
    span: float

    @property
    def glow(self) -> float:
        return max(0.0, min(1.0, self.life / self.span))

    def ends(self) -> tuple[Vec, Vec]:
        arm = self.half.rotated(self.angle)
        return self.position - arm, self.position + arm


@dataclass
class Banner:
    text: str
    life: float
    span: float

    @property
    def glow(self) -> float:
        return max(0.0, min(1.0, self.life / min(self.span, 0.6)))


class Effects:
    def __init__(self, width: float, height: float, seed: int | None = None) -> None:
        self.width = float(width)
        self.height = float(height)
        self.rng = random.Random(seed)
        self.sparks: list[Spark] = []
        self.shards: list[Shard] = []
        self.banner: Banner | None = None
        self.shake = 0.0

    def handle(self, events: Iterable[Event]) -> None:
        for event in events:
            if event.kind is EventKind.ROCK_DESTROYED and event.position is not None:
                size = event.size or RockSize.SMALL
                self.burst(event.position, SPARKS_PER_ROCK[size], 40.0 + 25.0 * size, event.velocity * 0.4)
            elif event.kind is EventKind.SHIP_DESTROYED and event.position is not None:
                self.wreck(event.position, event.heading, event.velocity)
                self.burst(event.position, 24, 140.0, event.velocity * 0.3)
                self.shake = SHAKE_TIME
            elif event.kind is EventKind.HYPERSPACE:
                for point in (event.origin, event.position):
                    if point is not None:
                        self.burst(point, 10, 180.0, ZERO, life=0.35)
            elif event.kind is EventKind.WAVE_STARTED:
                self.announce(f"WAVE {event.wave}")
            elif event.kind is EventKind.EXTRA_LIFE:
                self.announce("EXTRA SHIP")

    def announce(self, text: str, seconds: float = 1.8) -> None:
        self.banner = Banner(text=text, life=seconds, span=seconds)

    def burst(self, center: Vec, count: int, speed: float, carried: Vec, life: float = 0.8) -> None:
        for _ in range(count):
            course = Vec.from_heading(self.rng.uniform(0.0, 360.0), speed * self.rng.uniform(0.3, 1.0))
            span = life * self.rng.uniform(0.6, 1.0)
            self.sparks.append(Spark(position=center, velocity=course + carried, life=span, span=span))

    def wreck(self, center: Vec, heading: float, carried: Vec) -> None:
        corners = list(SHIP_HULL)
        for start, end in zip(corners, corners[1:] + corners[:1]):
            middle = ((start + end) / 2).rotated(heading)
            outward = middle.normalized() * self.rng.uniform(25.0, 70.0)
            span = self.rng.uniform(1.2, 1.8)
            self.shards.append(
                Shard(
                    position=center + middle,
                    velocity=carried * 0.3 + outward,
                    half=((end - start) / 2).rotated(heading),
                    angle=0.0,
                    spin=self.rng.uniform(-240.0, 240.0),
                    life=span,
                    span=span,
                )
            )

    def update(self, dt: float) -> None:
        slowdown = math.exp(-1.5 * dt)
        living = []
        for spark in self.sparks:
            spark.life -= dt
            if spark.life <= 0:
                continue
            spark.velocity = spark.velocity * slowdown
            spark.position = wrap(spark.position + spark.velocity * dt, self.width, self.height)
            living.append(spark)
        self.sparks = living
        floating = []
        for shard in self.shards:
            shard.life -= dt
            if shard.life <= 0:
                continue
            shard.velocity = shard.velocity * slowdown
            shard.position = wrap(shard.position + shard.velocity * dt, self.width, self.height)
            shard.angle = (shard.angle + shard.spin * dt) % 360.0
            floating.append(shard)
        self.shards = floating
        if self.banner is not None:
            self.banner.life -= dt
            if self.banner.life <= 0:
                self.banner = None
        self.shake = max(0.0, self.shake - dt)

    def offset(self) -> Vec:
        if self.shake <= 0:
            return ZERO
        strength = SHAKE_REACH * self.shake / SHAKE_TIME
        return Vec(self.rng.uniform(-1.0, 1.0), self.rng.uniform(-1.0, 1.0)) * strength
