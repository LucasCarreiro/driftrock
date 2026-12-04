from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from enum import Enum

from .entities import SHIP_HULL, Rock, Shot, Ship
from .geometry import ZERO, Vec, jagged_outline, point_in_polygon, wrap, wrapped_delta, wrapped_distance
from .rules import ROCK_CLASSES, RockSize, Rules

SMALLEST_SIDE = 200


class Phase(Enum):
    PLAYING = "playing"
    RESPAWNING = "respawning"
    WAVE_CLEAR = "wave-clear"
    GAME_OVER = "game-over"
    WON = "won"


class EventKind(Enum):
    SHOT = "shot"
    ROCK_DESTROYED = "rock-destroyed"
    SHIP_DESTROYED = "ship-destroyed"
    SHIP_RESPAWNED = "ship-respawned"
    HYPERSPACE = "hyperspace"
    EXTRA_LIFE = "extra-life"
    WAVE_STARTED = "wave-started"
    WAVE_CLEARED = "wave-cleared"
    GAME_OVER = "game-over"
    WON = "won"


@dataclass(frozen=True)
class Event:
    kind: EventKind
    position: Vec | None = None
    origin: Vec | None = None
    velocity: Vec = ZERO
    size: RockSize | None = None
    points: int = 0
    wave: int = 0
    heading: float = 0.0


@dataclass(frozen=True)
class Controls:
    left: bool = False
    right: bool = False
    thrust: bool = False
    fire: bool = False
    hyperspace: bool = False


IDLE = Controls()


@dataclass
class Stats:
    time: float = 0.0
    shots_fired: int = 0
    shots_hit: int = 0
    ships_lost: int = 0
    jumps: int = 0
    rocks: dict[RockSize, int] = field(default_factory=lambda: {size: 0 for size in RockSize})

    @property
    def rocks_destroyed(self) -> int:
        return sum(self.rocks.values())

    @property
    def accuracy(self) -> float:
        if not self.shots_fired:
            return 0.0
        return self.shots_hit / self.shots_fired


class World:
    def __init__(
        self,
        width: float = 960,
        height: float = 720,
        rules: Rules | None = None,
        seed: int | None = None,
    ) -> None:
        if width < SMALLEST_SIDE or height < SMALLEST_SIDE:
            raise ValueError(f"the playfield must be at least {SMALLEST_SIDE}x{SMALLEST_SIDE}")
        self.width = float(width)
        self.height = float(height)
        self.rules = rules or Rules()
        self.rng = random.Random(seed)
        self.score = 0
        self.lives = self.rules.lives
        self.wave = 0
        self.phase = Phase.PLAYING
        self.ship: Ship | None = Ship(position=self.center)
        self.rocks: list[Rock] = []
        self.shots: list[Shot] = []
        self.stats = Stats()
        self.pending: list[Event] = []
        self._timer = 0.0
        self._reload = 0.0
        self._jump_wait = 0.0
        self._next_bonus = self.rules.extra_life_every
        self._begin_wave(self.rules.start_wave, self.pending)

    @property
    def center(self) -> Vec:
        return Vec(self.width / 2, self.height / 2)

    @property
    def is_over(self) -> bool:
        return self.phase in (Phase.GAME_OVER, Phase.WON)

    @property
    def can_jump(self) -> bool:
        return self.ship is not None and self._jump_wait <= 0.0 and not self.is_over

    @property
    def shot_range(self) -> float:
        return self.rules.shot_speed * self.rules.shot_life

    def step(self, dt: float, controls: Controls = IDLE) -> list[Event]:
        if dt < 0:
            raise ValueError("time cannot run backwards")
        events, self.pending = self.pending, []
        if self.is_over:
            self._drift(dt)
            return events
        self.stats.time += dt
        self._reload = max(0.0, self._reload - dt)
        self._jump_wait = max(0.0, self._jump_wait - dt)
        if self.ship is not None:
            self._pilot(self.ship, controls, dt, events)
        self._drift(dt)
        self._resolve_shots(dt, events)
        self._resolve_ship(events)
        self._advance(dt, events)
        return events

    def _pilot(self, ship: Ship, controls: Controls, dt: float, events: list[Event]) -> None:
        rules = self.rules
        turn = (int(controls.right) - int(controls.left)) * rules.turn_rate * dt
        ship.heading = (ship.heading + turn) % 360.0
        ship.thrusting = controls.thrust
        velocity = ship.velocity
        if controls.thrust:
            velocity = velocity + Vec.from_heading(ship.heading, rules.thrust * dt)
        velocity = velocity * math.exp(-rules.drag * dt)
        ship.velocity = velocity.clamped(rules.max_speed)
        ship.position = wrap(ship.position + ship.velocity * dt, self.width, self.height)
        ship.shield = max(0.0, ship.shield - dt)
        if controls.fire:
            self._fire(ship, events)
        if controls.hyperspace:
            self._jump(ship, events)

    def _fire(self, ship: Ship, events: list[Event]) -> None:
        if self._reload > 0.0 or len(self.shots) >= self.rules.max_shots:
            return
        course = Vec.from_heading(ship.heading, self.rules.shot_speed)
        shot = Shot(
            position=wrap(ship.nose(), self.width, self.height),
            velocity=ship.velocity + course,
            life=self.rules.shot_life,
        )
        self.shots.append(shot)
        self._reload = self.rules.fire_interval
        self.stats.shots_fired += 1
        events.append(Event(EventKind.SHOT, position=shot.position, velocity=shot.velocity))

    def _jump(self, ship: Ship, events: list[Event]) -> None:
        if self._jump_wait > 0.0:
            return
        origin = ship.position
        candidates = [
            Vec(self.rng.uniform(0, self.width), self.rng.uniform(0, self.height))
            for _ in range(self.rules.hyperspace_tries)
        ]
        ship.position = max(candidates, key=self._room_around)
        ship.velocity = ZERO
        self._jump_wait = self.rules.hyperspace_cooldown
        self.stats.jumps += 1
        events.append(Event(EventKind.HYPERSPACE, position=ship.position, origin=origin))

    def _room_around(self, point: Vec) -> float:
        if not self.rocks:
            return math.inf
        return min(
            wrapped_distance(point, rock.position, self.width, self.height) - rock.radius
            for rock in self.rocks
        )

    def _drift(self, dt: float) -> None:
        for rock in self.rocks:
            rock.position = wrap(rock.position + rock.velocity * dt, self.width, self.height)
            rock.angle = (rock.angle + rock.spin * dt) % 360.0
        flying = []
        for shot in self.shots:
            shot.life -= dt
            if shot.life <= 0.0:
                continue
            shot.position = wrap(shot.position + shot.velocity * dt, self.width, self.height)
            flying.append(shot)
        self.shots = flying

    def _resolve_shots(self, dt: float, events: list[Event]) -> None:
        flying = []
        for shot in self.shots:
            halfway = wrap(shot.position - shot.velocity * (dt / 2), self.width, self.height)
            target = next(
                (
                    rock
                    for rock in self.rocks
                    if rock.contains(shot.position, self.width, self.height)
                    or rock.contains(halfway, self.width, self.height)
                ),
                None,
            )
            if target is None:
                flying.append(shot)
                continue
            self.stats.shots_hit += 1
            self._shatter(target, shot.velocity, events)
        self.shots = flying

    def _shatter(self, rock: Rock, impact: Vec, events: list[Event]) -> None:
        self.rocks.remove(rock)
        self.stats.rocks[rock.size] += 1
        events.append(
            Event(
                EventKind.ROCK_DESTROYED,
                position=rock.position,
                velocity=rock.velocity,
                size=rock.size,
                points=rock.points,
            )
        )
        self._award(rock.points, events)
        smaller = rock.size.smaller
        if smaller is None:
            return
        if impact.length_squared() > 0:
            course = impact.normalized()
        else:
            course = Vec.from_heading(self.rng.uniform(0.0, 360.0))
        carried = rock.velocity * self.rules.inherit_velocity
        for side in (-1.0, 1.0):
            swerve = 90.0 + self.rng.uniform(-self.rules.split_spread, self.rules.split_spread)
            self.rocks.append(self._make_rock(smaller, rock.position, course.rotated(side * swerve), carried))

    def _award(self, points: int, events: list[Event]) -> None:
        self.score += points
        every = self.rules.extra_life_every
        while every and self.score >= self._next_bonus:
            self.lives += 1
            self._next_bonus += every
            events.append(Event(EventKind.EXTRA_LIFE, points=self.score))

    def _make_rock(self, size: RockSize, position: Vec, course: Vec, carried: Vec = ZERO) -> Rock:
        kind = ROCK_CLASSES[size]
        speed = self.rng.uniform(kind.min_speed, kind.max_speed) * self.rules.speed_factor(self.wave)
        return Rock(
            position=position,
            velocity=course.normalized() * speed + carried,
            size=size,
            outline=jagged_outline(self.rng, kind.radius, kind.corners),
            angle=self.rng.uniform(0.0, 360.0),
            spin=self.rng.uniform(-kind.spin, kind.spin),
        )

    def _resolve_ship(self, events: list[Event]) -> None:
        ship = self.ship
        if ship is None or ship.shielded:
            return
        for rock in self.rocks:
            if self._touching(ship, rock):
                self._lose_ship(ship, rock, events)
                return

    def _touching(self, ship: Ship, rock: Rock) -> bool:
        gap = wrapped_delta(ship.position, rock.position, self.width, self.height)
        if gap.length() > rock.radius + self.rules.ship_radius:
            return False
        for corner in SHIP_HULL:
            relative = corner.rotated(ship.heading) - gap
            if point_in_polygon(relative.rotated(-rock.angle), rock.outline):
                return True
        for corner in rock.outline:
            relative = gap + corner.rotated(rock.angle)
            if point_in_polygon(relative.rotated(-ship.heading), SHIP_HULL):
                return True
        return False

    def _lose_ship(self, ship: Ship, rock: Rock, events: list[Event]) -> None:
        self.ship = None
        self.stats.ships_lost += 1
        events.append(
            Event(
                EventKind.SHIP_DESTROYED,
                position=ship.position,
                velocity=ship.velocity,
                heading=ship.heading,
            )
        )
        impact = ship.velocity - rock.velocity
        self._shatter(rock, impact, events)
        self.lives -= 1
        if self.lives <= 0:
            self.lives = 0
            self.phase = Phase.GAME_OVER
            events.append(Event(EventKind.GAME_OVER, points=self.score, wave=self.wave))
        else:
            self.phase = Phase.RESPAWNING
            self._timer = self.rules.respawn_delay

    def _center_is_clear(self) -> bool:
        clearance = min(self.rules.respawn_clearance, min(self.width, self.height) * 0.3)
        return all(
            wrapped_distance(rock.position, self.center, self.width, self.height) - rock.radius >= clearance
            for rock in self.rocks
        )

    def _advance(self, dt: float, events: list[Event]) -> None:
        if self.phase is Phase.RESPAWNING:
            self._timer -= dt
            out_of_patience = self._timer <= -self.rules.respawn_patience
            if self._timer <= 0.0 and (out_of_patience or self._center_is_clear()):
                self.ship = Ship(position=self.center, shield=self.rules.respawn_shield)
                self.phase = Phase.PLAYING
                events.append(Event(EventKind.SHIP_RESPAWNED, position=self.center))
            return
        if self.phase is Phase.PLAYING and not self.rocks:
            events.append(Event(EventKind.WAVE_CLEARED, wave=self.wave))
            if self.rules.waves and self.wave >= self.rules.waves:
                self.phase = Phase.WON
                events.append(Event(EventKind.WON, points=self.score, wave=self.wave))
                return
            self.phase = Phase.WAVE_CLEAR
            self._timer = self.rules.wave_pause
            return
        if self.phase is Phase.WAVE_CLEAR:
            self._timer -= dt
            if self._timer <= 0.0:
                self.phase = Phase.PLAYING
                self._begin_wave(self.wave + 1, events)

    def _begin_wave(self, number: int, events: list[Event]) -> None:
        self.wave = number
        anchor = self.ship.position if self.ship is not None else self.center
        for _ in range(self.rules.rocks_in_wave(number)):
            position = self._spawn_point(anchor)
            course = Vec.from_heading(self.rng.uniform(0.0, 360.0))
            self.rocks.append(self._make_rock(RockSize.LARGE, position, course))
        events.append(Event(EventKind.WAVE_STARTED, wave=number))

    def _spawn_point(self, anchor: Vec) -> Vec:
        clearance = min(self.rules.spawn_clearance, min(self.width, self.height) * 0.4)
        best, best_room = anchor, -1.0
        for _ in range(100):
            point = Vec(self.rng.uniform(0, self.width), self.rng.uniform(0, self.height))
            room = wrapped_distance(point, anchor, self.width, self.height)
            if room >= clearance:
                return point
            if room > best_room:
                best, best_room = point, room
        return best
