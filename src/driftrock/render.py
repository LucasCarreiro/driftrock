from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Sequence

import pygame

from .effects import Effects
from .entities import SHIP_HULL
from .geometry import ZERO, Vec, ghost_offsets, transformed
from .world import World

SPACE = (5, 7, 16)
INK = (232, 238, 255)
DIM = (128, 138, 170)
AMBER = (255, 186, 72)
SHIELD = (96, 196, 255)
FLAME = (255, 140, 60)
FLAME_SHAPE = (Vec(-5.0, 9.0), Vec(0.0, 21.0), Vec(5.0, 9.0))
ICON = tuple(corner * 0.6 for corner in SHIP_HULL)
MOST_ICONS = 8
SHIP_REACH = 24.0

Color = tuple[int, int, int]


@dataclass(frozen=True)
class Overlay:
    title: str
    lines: Sequence[str] = ()
    backdrop: bool = True
    footer: str = ""


def faded(color: Color, amount: float) -> Color:
    amount = max(0.0, min(1.0, amount))
    return tuple(round(base + (channel - base) * amount) for channel, base in zip(color, SPACE))


class Renderer:
    def __init__(self, width: int, height: int, seed: int | None = None) -> None:
        if not pygame.font.get_init():
            pygame.font.init()
        self.width = width
        self.height = height
        rng = random.Random(seed)
        count = max(40, width * height // 6000)
        self.stars = [
            (
                rng.uniform(0, width),
                rng.uniform(0, height),
                rng.uniform(0.2, 0.85),
                rng.uniform(0.4, 2.2),
                rng.uniform(0.0, math.tau),
            )
            for _ in range(count)
        ]
        scale = min(width / 960, height / 720, 1.0)
        self.huge = pygame.font.Font(None, round(88 * max(scale, 0.6)))
        self.large = pygame.font.Font(None, round(46 * max(scale, 0.7)))
        self.small = pygame.font.Font(None, round(26 * max(scale, 0.7)))
        self.spacing = self.small.get_linesize() + 10
        self.clock = 0.0

    def tick(self, dt: float) -> None:
        self.clock += dt

    def draw(
        self,
        surface: pygame.Surface,
        world: World,
        effects: Effects | None = None,
        *,
        best: int = 0,
        hud: bool = True,
        overlay: Overlay | None = None,
        toast: str | None = None,
    ) -> None:
        surface.fill(SPACE)
        self._stars(surface)
        shift = effects.offset() if effects is not None else ZERO
        for rock in world.rocks:
            shape = transformed(rock.outline, rock.angle, ZERO)
            self._outline(surface, world, shape, rock.position + shift, rock.radius, INK, 2)
        for shot in world.shots:
            for offset in ghost_offsets(shot.position + shift, 3.0, world.width, world.height):
                pygame.draw.circle(surface, INK, (shot.position + shift + offset).as_tuple(), 2)
        if world.ship is not None:
            self._ship(surface, world, shift)
        if effects is not None:
            self._effects(surface, effects, shift)
        if hud:
            self._hud(surface, world, best)
        quiet = overlay is not None and overlay.backdrop
        if effects is not None and effects.banner is not None and not quiet:
            self._text(
                surface,
                self.large,
                effects.banner.text,
                AMBER,
                center=(self.width / 2, self.height * 0.28),
                alpha=effects.banner.glow,
            )
        if overlay is not None:
            self._overlay(surface, overlay)
        if toast:
            self._text(surface, self.small, toast, DIM, center=(self.width / 2, self.height - 28))

    def _stars(self, surface: pygame.Surface) -> None:
        for x, y, brightness, speed, phase in self.stars:
            glow = brightness * (0.7 + 0.3 * math.sin(self.clock * speed + phase))
            surface.fill(faded(INK, glow), (int(x), int(y), 2, 2))

    def _outline(
        self,
        surface: pygame.Surface,
        world: World,
        shape: Sequence[Vec],
        position: Vec,
        reach: float,
        color: Color,
        width: int,
    ) -> None:
        for offset in ghost_offsets(position, reach, world.width, world.height):
            anchor = position + offset
            points = [(anchor.x + corner.x, anchor.y + corner.y) for corner in shape]
            pygame.draw.lines(surface, color, True, points, width)

    def _ship(self, surface: pygame.Surface, world: World, shift: Vec) -> None:
        ship = world.ship
        position = ship.position + shift
        blinking = ship.shielded and int(self.clock * 10) % 2 == 1
        if not blinking:
            shape = transformed(SHIP_HULL, ship.heading, ZERO)
            self._outline(surface, world, shape, position, SHIP_REACH, INK, 2)
        if ship.thrusting and int(self.clock * 24) % 2 == 0:
            flame = transformed(FLAME_SHAPE, ship.heading, ZERO)
            self._outline(surface, world, flame, position, SHIP_REACH, FLAME, 2)
        if ship.shielded:
            color = faded(SHIELD, 0.35 + 0.65 * min(1.0, ship.shield))
            for offset in ghost_offsets(position, SHIP_REACH, world.width, world.height):
                pygame.draw.circle(surface, color, (position + offset).as_tuple(), SHIP_REACH, 1)

    def _effects(self, surface: pygame.Surface, effects: Effects, shift: Vec) -> None:
        for spark in effects.sparks:
            size = 3 if spark.glow > 0.5 else 2
            corner = (int(spark.position.x + shift.x), int(spark.position.y + shift.y))
            surface.fill(faded(AMBER, spark.glow), (*corner, size, size))
        for shard in effects.shards:
            start, end = shard.ends()
            pygame.draw.line(surface, faded(INK, shard.glow), (start + shift).as_tuple(), (end + shift).as_tuple(), 2)

    def _hud(self, surface: pygame.Surface, world: World, best: int) -> None:
        self._text(surface, self.large, f"{world.score:,}", INK, topleft=(18, 12))
        for index in range(min(world.lives, MOST_ICONS)):
            anchor = Vec(30 + index * 22, 66)
            points = [(anchor + corner).as_tuple() for corner in ICON]
            pygame.draw.lines(surface, INK, True, points, 1)
        if world.lives > MOST_ICONS:
            self._text(
                surface, self.small, f"+{world.lives - MOST_ICONS}", INK, topleft=(22 + MOST_ICONS * 22, 58)
            )
        self._text(surface, self.small, f"BEST {max(best, world.score):,}", DIM, center=(self.width / 2, 24))
        self._text(surface, self.small, f"WAVE {world.wave}", DIM, topright=(self.width - 18, 16))

    def _overlay(self, surface: pygame.Surface, overlay: Overlay) -> None:
        if overlay.backdrop:
            veil = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
            veil.fill((*SPACE, 150))
            surface.blit(veil, (0, 0))
        top = self.height * 0.36
        if overlay.title:
            self._text(surface, self.huge, overlay.title, INK, center=(self.width / 2, top))
        line_y = top + self.huge.get_linesize() * 0.8
        for index, line in enumerate(overlay.lines):
            if line:
                color = AMBER if index == 0 else DIM
                self._text(surface, self.small, line, color, center=(self.width / 2, line_y))
            line_y += self.spacing
        if overlay.footer:
            self._text(surface, self.small, overlay.footer, DIM, center=(self.width / 2, self.height - 60))

    def _text(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        text: str,
        color: Color,
        *,
        center: tuple[float, float] | None = None,
        topleft: tuple[float, float] | None = None,
        topright: tuple[float, float] | None = None,
        alpha: float | None = None,
    ) -> pygame.Rect:
        image = font.render(text, True, color)
        if alpha is not None:
            image.set_alpha(round(255 * max(0.0, min(1.0, alpha))))
        if center is not None:
            box = image.get_rect(center=center)
        elif topright is not None:
            box = image.get_rect(topright=topright)
        else:
            box = image.get_rect(topleft=topleft or (0, 0))
        surface.blit(image, box)
        return box
