from __future__ import annotations

import math
import random
from array import array
from typing import Iterable

import pygame

from .world import Event, EventKind

RATE = 22050
PEAK = 32767
SHAPES = ("square", "sine", "saw")


def _envelope(index: int, total: int, curve: float) -> float:
    return (1.0 - index / total) ** curve


def _pack(values: list[float], volume: float) -> array:
    if not 0.0 <= volume <= 1.0:
        raise ValueError("volume must be between 0 and 1")
    peak = max((abs(value) for value in values), default=0.0)
    scale = volume * PEAK / peak if peak > 0 else 0.0
    return array("h", (int(round(value * scale)) for value in values))


def _length(seconds: float, rate: int) -> int:
    if seconds <= 0:
        raise ValueError("a sound must last longer than zero seconds")
    return max(1, int(round(seconds * rate)))


def sweep(
    start: float,
    end: float,
    seconds: float,
    volume: float = 0.3,
    shape: str = "square",
    curve: float = 1.0,
    rate: int = RATE,
) -> array:
    if shape not in SHAPES:
        raise ValueError(f"unknown wave shape {shape!r}; choose from {', '.join(SHAPES)}")
    total = _length(seconds, rate)
    values = []
    phase = 0.0
    for index in range(total):
        frequency = start + (end - start) * index / total
        phase = (phase + frequency / rate) % 1.0
        if shape == "square":
            level = 1.0 if phase < 0.5 else -1.0
        elif shape == "sine":
            level = math.sin(math.tau * phase)
        else:
            level = 2.0 * phase - 1.0
        values.append(level * _envelope(index, total, curve))
    return _pack(values, volume)


def rumble(
    seconds: float,
    volume: float,
    rng: random.Random,
    smoothing: float = 0.2,
    curve: float = 2.0,
    rate: int = RATE,
) -> array:
    if not 0.0 < smoothing <= 1.0:
        raise ValueError("smoothing must be above 0 and at most 1")
    total = _length(seconds, rate)
    values = []
    level = 0.0
    for index in range(total):
        level += smoothing * (rng.uniform(-1.0, 1.0) - level)
        values.append(level * _envelope(index, total, curve))
    return _pack(values, volume)


def silence(seconds: float, rate: int = RATE) -> array:
    return array("h", bytes(2 * _length(seconds, rate)))


def joined(*parts: array) -> array:
    result = array("h")
    for part in parts:
        result.extend(part)
    return result


def stereo(samples: array) -> array:
    doubled = array("h", bytes(4 * len(samples)))
    doubled[0::2] = samples
    doubled[1::2] = samples
    return doubled


def library(rate: int = RATE, seed: int = 7) -> dict[str, array]:
    rng = random.Random(seed)
    return {
        "shot": sweep(1500, 320, 0.11, 0.22, "square", 1.2, rate),
        "bang-3": rumble(0.75, 0.6, rng, 0.08, 1.6, rate),
        "bang-2": rumble(0.45, 0.5, rng, 0.16, 1.8, rate),
        "bang-1": rumble(0.25, 0.4, rng, 0.3, 2.0, rate),
        "ship": rumble(1.1, 0.7, rng, 0.05, 1.3, rate),
        "thrust": rumble(0.5, 0.16, rng, 0.04, 0.0, rate),
        "jump": sweep(180, 1700, 0.32, 0.2, "sine", 0.6, rate),
        "life": joined(
            sweep(880, 880, 0.09, 0.2, "square", 0.3, rate),
            silence(0.04, rate),
            sweep(1320, 1320, 0.14, 0.2, "square", 0.8, rate),
        ),
        "wave": sweep(330, 660, 0.25, 0.15, "saw", 0.8, rate),
    }


def sound_for(event: Event) -> str | None:
    if event.kind is EventKind.SHOT:
        return "shot"
    if event.kind is EventKind.ROCK_DESTROYED and event.size is not None:
        return f"bang-{int(event.size)}"
    if event.kind is EventKind.SHIP_DESTROYED:
        return "ship"
    if event.kind is EventKind.HYPERSPACE:
        return "jump"
    if event.kind is EventKind.EXTRA_LIFE:
        return "life"
    if event.kind is EventKind.WAVE_STARTED:
        return "wave"
    return None


class SoundBank:
    def __init__(self, enabled: bool = True) -> None:
        self.available = False
        self.muted = False
        self.sounds: dict = {}
        self._engine = None
        if enabled:
            self._open()

    def _open(self) -> None:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=RATE, size=-16, channels=1, buffer=512)
            settings = pygame.mixer.get_init()
            if not settings:
                return
            frequency, size, channels = settings
            if size != -16:
                return
            self.sounds = {}
            for name, samples in library(frequency).items():
                if channels == 2:
                    samples = stereo(samples)
                elif channels != 1:
                    return
                self.sounds[name] = pygame.mixer.Sound(buffer=samples.tobytes())
        except (pygame.error, ValueError):
            self.sounds = {}
            return
        self.available = True

    @property
    def active(self) -> bool:
        return self.available and not self.muted

    def play(self, name: str) -> None:
        if not self.active:
            return
        sound = self.sounds.get(name)
        if sound is not None:
            sound.play()

    def react(self, events: Iterable[Event]) -> None:
        for event in events:
            name = sound_for(event)
            if name is not None:
                self.play(name)

    def engine(self, running: bool) -> None:
        if running and self.active:
            if self._engine is None or not self._engine.get_busy():
                self._engine = self.sounds["thrust"].play(loops=-1)
        elif self._engine is not None:
            self._engine.stop()
            self._engine = None

    def toggle(self) -> bool:
        self.muted = not self.muted
        if self.muted:
            self.stop()
        return self.muted

    def stop(self) -> None:
        self._engine = None
        if self.available and pygame.mixer.get_init():
            pygame.mixer.stop()
