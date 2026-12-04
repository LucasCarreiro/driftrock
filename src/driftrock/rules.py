from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class RockSize(IntEnum):
    SMALL = 1
    MEDIUM = 2
    LARGE = 3

    @property
    def smaller(self) -> RockSize | None:
        if self is RockSize.SMALL:
            return None
        return RockSize(self - 1)

    @property
    def label(self) -> str:
        return self.name.lower()


@dataclass(frozen=True)
class RockClass:
    radius: float
    points: int
    min_speed: float
    max_speed: float
    corners: int
    spin: float


ROCK_CLASSES = {
    RockSize.LARGE: RockClass(radius=48.0, points=20, min_speed=30.0, max_speed=70.0, corners=12, spin=40.0),
    RockSize.MEDIUM: RockClass(radius=26.0, points=50, min_speed=50.0, max_speed=105.0, corners=10, spin=70.0),
    RockSize.SMALL: RockClass(radius=13.0, points=100, min_speed=75.0, max_speed=150.0, corners=8, spin=110.0),
}


@dataclass(frozen=True)
class Rules:
    lives: int = 3
    start_wave: int = 1
    waves: int = 0
    turn_rate: float = 270.0
    thrust: float = 330.0
    drag: float = 0.45
    max_speed: float = 420.0
    ship_radius: float = 13.0
    shot_speed: float = 520.0
    shot_life: float = 0.95
    max_shots: int = 6
    fire_interval: float = 0.16
    hyperspace_cooldown: float = 1.2
    hyperspace_tries: int = 3
    respawn_delay: float = 2.0
    respawn_clearance: float = 110.0
    respawn_patience: float = 5.0
    respawn_shield: float = 2.5
    spawn_clearance: float = 220.0
    first_wave_rocks: int = 4
    most_rocks: int = 11
    wave_speedup: float = 0.08
    top_speedup: float = 1.6
    wave_pause: float = 2.0
    extra_life_every: int = 10_000
    split_spread: float = 35.0
    inherit_velocity: float = 0.35

    def __post_init__(self) -> None:
        if self.lives < 1:
            raise ValueError("lives must be at least 1")
        if self.start_wave < 1:
            raise ValueError("the starting wave must be at least 1")
        if self.waves < 0:
            raise ValueError("waves must be 0 (endless) or more")
        if self.waves and self.waves < self.start_wave:
            raise ValueError(
                f"the last wave ({self.waves}) comes before the starting wave ({self.start_wave})"
            )
        if self.max_shots < 1:
            raise ValueError("at least one shot must be allowed on screen")
        if self.first_wave_rocks < 1 or self.most_rocks < self.first_wave_rocks:
            raise ValueError("a wave needs at least one rock and the cap cannot be below the first wave")
        if self.extra_life_every < 0:
            raise ValueError("extra_life_every must be 0 (never) or positive")
        if self.hyperspace_tries < 1:
            raise ValueError("hyperspace needs at least one landing try")

    def rocks_in_wave(self, wave: int) -> int:
        return min(self.first_wave_rocks + max(wave, 1) - 1, self.most_rocks)

    def speed_factor(self, wave: int) -> float:
        return min(1.0 + self.wave_speedup * (max(wave, 1) - 1), self.top_speedup)
