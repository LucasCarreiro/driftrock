from __future__ import annotations

import math
from dataclasses import dataclass

from .entities import Rock, Ship
from .geometry import Vec, turn_towards, wrapped_delta
from .world import IDLE, Controls, World


def intercept(offset: Vec, drift: Vec, speed: float) -> Vec | None:
    a = drift.dot(drift) - speed * speed
    b = 2.0 * offset.dot(drift)
    c = offset.dot(offset)
    if abs(a) < 1e-9:
        if abs(b) < 1e-9:
            return None
        time = -c / b
        return offset + drift * time if time > 0 else None
    discriminant = b * b - 4.0 * a * c
    if discriminant < 0:
        return None
    root = math.sqrt(discriminant)
    times = sorted(t for t in ((-b - root) / (2.0 * a), (-b + root) / (2.0 * a)) if t > 0)
    if not times:
        return None
    return offset + drift * times[0]


@dataclass
class Autopilot:
    aim_tolerance: float = 4.0
    panic_margin: float = 26.0
    reach: float = 0.85
    turn_cost: float = 1.6
    cruise: float = 110.0
    heading_slack: float = 25.0

    def decide(self, world: World) -> Controls:
        ship = world.ship
        if ship is None or world.is_over or not world.rocks:
            return IDLE
        if world.can_jump and self.in_danger(world, ship):
            return Controls(hyperspace=True)
        aim = self.best_aim(world, ship)
        if aim is None:
            return IDLE
        turn = turn_towards(ship.heading, aim.heading())
        in_range = aim.length() <= world.shot_range * self.reach
        approach = not in_range and abs(turn) <= self.heading_slack and ship.velocity.length() < self.cruise
        return Controls(
            left=turn < -self.aim_tolerance / 2,
            right=turn > self.aim_tolerance / 2,
            thrust=approach,
            fire=in_range and abs(turn) <= self.aim_tolerance,
        )

    def in_danger(self, world: World, ship: Ship) -> bool:
        if ship.shield > 0.3:
            return False
        for rock in world.rocks:
            offset = wrapped_delta(ship.position, rock.position, world.width, world.height)
            gap = offset.length() - rock.radius - world.rules.ship_radius
            closing = (rock.velocity - ship.velocity).dot(offset) < 0
            if gap < self.panic_margin and (closing or gap < self.panic_margin / 3):
                return True
        return False

    def best_aim(self, world: World, ship: Ship) -> Vec | None:
        best: tuple[float, Vec] | None = None
        for rock in world.rocks:
            aim = self.aim_at(world, ship, rock)
            if aim is None:
                continue
            cost = aim.length() + abs(turn_towards(ship.heading, aim.heading())) * self.turn_cost
            if best is None or cost < best[0]:
                best = (cost, aim)
        return None if best is None else best[1]

    def aim_at(self, world: World, ship: Ship, rock: Rock) -> Vec | None:
        offset = wrapped_delta(ship.position, rock.position, world.width, world.height)
        return intercept(offset, rock.velocity - ship.velocity, world.rules.shot_speed)
