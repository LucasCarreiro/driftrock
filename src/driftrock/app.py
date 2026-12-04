from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from pathlib import Path
from typing import Callable

import pygame

from .autopilot import Autopilot
from .effects import Effects
from .render import Overlay, Renderer
from .rules import Rules
from .scores import Entry, ScoreBoard, default_path
from .sound import SoundBank
from .world import IDLE, Controls, Phase, World

FPS = 60
STEP = 1.0 / FPS
LONGEST_FRAME = 0.25
DEMO_RESTART = 3.0
REPLAY_GUARD = 0.75
TOAST_TIME = 2.5

KEYMAP = {
    "left": (pygame.K_LEFT, pygame.K_a),
    "right": (pygame.K_RIGHT, pygame.K_d),
    "thrust": (pygame.K_UP, pygame.K_w),
    "fire": (pygame.K_SPACE,),
    "hyperspace": (pygame.K_DOWN, pygame.K_s, pygame.K_LSHIFT, pygame.K_RSHIFT),
}
CONFIRM = (pygame.K_RETURN, pygame.K_KP_ENTER)
PAUSE = (pygame.K_p, pygame.K_ESCAPE)


class Scene(Enum):
    TITLE = "title"
    PLAYING = "playing"
    PAUSED = "paused"
    OVER = "over"


def controls_from_keys(pressed) -> Controls:
    def held(action: str) -> bool:
        return any(pressed[key] for key in KEYMAP[action])

    return Controls(
        left=held("left"),
        right=held("right"),
        thrust=held("thrust"),
        fire=held("fire"),
        hyperspace=held("hyperspace"),
    )


@dataclass
class Options:
    width: int = 960
    height: int = 720
    fullscreen: bool = False
    sound: bool = True
    seed: int | None = None
    rules: Rules = field(default_factory=Rules)
    scores_path: Path | None = None
    screenshot_dir: Path | None = None
    demo: bool = False
    frames: int | None = None


class Game:
    def __init__(self, options: Options | None = None, scoreboard: ScoreBoard | None = None) -> None:
        self.options = options or Options()
        self.scores = scoreboard or ScoreBoard(self.options.scores_path or default_path())
        self.seeds = random.Random(self.options.seed)
        self.pilot = Autopilot()
        self.scene = Scene.TITLE
        self.world = self._new_world()
        self.effects = self._new_effects()
        self.idle = 0.0
        self.rank: int | None = None
        self.toast: str | None = None
        self.toast_time = 0.0
        self.frames = 0
        self.lag = 0.0
        self.running = False
        self.screen: pygame.Surface | None = None
        self.renderer: Renderer | None = None
        self.sounds = SoundBank(enabled=False)
        self.clock: pygame.time.Clock | None = None
        self.read_controls: Callable[[], Controls] = self._keyboard
        if self.scores.problem:
            self.notify(self.scores.problem)

    def _new_world(self) -> World:
        return World(self.options.width, self.options.height, self.options.rules, seed=self.seeds.getrandbits(32))

    def _new_effects(self) -> Effects:
        return Effects(self.options.width, self.options.height, seed=self.seeds.getrandbits(32))

    def _keyboard(self) -> Controls:
        return controls_from_keys(pygame.key.get_pressed())

    def run(self) -> int:
        self.open()
        try:
            while self.running:
                self.frame()
        finally:
            self.close()
        return 0

    def open(self) -> None:
        pygame.display.init()
        pygame.font.init()
        flags = pygame.FULLSCREEN | pygame.SCALED if self.options.fullscreen else 0
        self.screen = pygame.display.set_mode((self.options.width, self.options.height), flags)
        pygame.display.set_caption("driftrock")
        self.renderer = Renderer(self.options.width, self.options.height, seed=self.options.seed)
        self.sounds = SoundBank(enabled=self.options.sound)
        self.clock = pygame.time.Clock()
        self.running = True

    def close(self) -> None:
        self.sounds.stop()
        pygame.quit()
        self.running = False

    def frame(self) -> None:
        if self.options.frames is None:
            elapsed = min(self.clock.tick(FPS) / 1000.0, LONGEST_FRAME)
        else:
            elapsed = STEP
        for event in pygame.event.get():
            self.handle(event)
        self.lag += elapsed
        while self.lag >= STEP - 1e-9:
            self.update(STEP)
            self.lag -= STEP
        self.draw()
        pygame.display.flip()
        self.frames += 1
        if self.options.frames is not None and self.frames >= self.options.frames:
            self.running = False

    def handle(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
        elif event.type == pygame.KEYDOWN:
            self.press(event.key)

    def press(self, key: int) -> None:
        if key == pygame.K_F12:
            self.screenshot()
        elif key == pygame.K_m:
            self.toggle_sound()
        elif self.scene is Scene.TITLE:
            if key == pygame.K_ESCAPE:
                self.running = False
            elif key in CONFIRM and not self.options.demo:
                self.start()
        elif self.scene is Scene.PLAYING:
            if key in PAUSE:
                self.scene = Scene.PAUSED
                self.sounds.engine(False)
        elif self.scene is Scene.PAUSED:
            if key in PAUSE:
                self.scene = Scene.PLAYING
            elif key == pygame.K_q:
                self.to_title()
        elif self.scene is Scene.OVER:
            if key in CONFIRM and self.idle >= REPLAY_GUARD:
                self.start()
            elif key == pygame.K_ESCAPE:
                self.to_title()

    def start(self) -> None:
        self.world = self._new_world()
        self.effects = self._new_effects()
        self.scene = Scene.PLAYING
        self.rank = None
        self.idle = 0.0

    def to_title(self) -> None:
        self.sounds.stop()
        self.world = self._new_world()
        self.effects = self._new_effects()
        self.scene = Scene.TITLE
        self.rank = None
        self.idle = 0.0

    def update(self, dt: float) -> None:
        if self.renderer is not None:
            self.renderer.tick(dt)
        if self.toast_time > 0:
            self.toast_time -= dt
            if self.toast_time <= 0:
                self.toast = None
        if self.scene is Scene.PAUSED:
            return
        if self.scene is Scene.TITLE:
            controls = self.pilot.decide(self.world)
        elif self.scene is Scene.PLAYING:
            controls = self.read_controls()
        else:
            controls = IDLE
        events = self.world.step(dt, controls)
        self.effects.handle(events)
        self.effects.update(dt)
        audible = self.scene is Scene.PLAYING or (self.options.demo and self.scene is Scene.TITLE)
        if audible:
            self.sounds.react(events)
        ship = self.world.ship
        self.sounds.engine(audible and ship is not None and ship.thrusting)
        if not self.world.is_over:
            return
        self.idle += dt
        if self.scene is Scene.PLAYING:
            self.scene = Scene.OVER
            self.idle = 0.0
            self.record()
        elif self.scene is Scene.TITLE and self.idle >= DEMO_RESTART:
            self.world = self._new_world()
            self.effects = self._new_effects()
            self.idle = 0.0

    def record(self) -> None:
        entry = Entry(
            score=self.world.score,
            wave=self.world.wave,
            date=date.today().isoformat(),
            seconds=round(self.world.stats.time, 1),
        )
        self.rank = self.scores.add(entry)
        if self.rank is None:
            return
        try:
            self.scores.save()
        except OSError as error:
            self.notify(f"Could not save the score: {error.strerror or error}")

    def overlay(self) -> Overlay | None:
        if self.scene is Scene.TITLE:
            if self.options.demo:
                return Overlay("", backdrop=False, footer="DEMO    ESC to quit")
            best = f"Best score {self.scores.best:,}" if self.scores.best else ""
            return Overlay(
                "DRIFTROCK",
                (
                    "Press ENTER to play",
                    best,
                    "Turn  LEFT/RIGHT or A/D      Thrust  UP or W",
                    "Fire  SPACE      Hyperspace  DOWN, S or SHIFT",
                    "Pause  P      Sound  M      Screenshot  F12",
                    "ESC to quit",
                ),
            )
        if self.scene is Scene.PAUSED:
            return Overlay("PAUSED", ("P or ESC to resume", "Q to give up this game"))
        if self.scene is Scene.OVER:
            title = "YOU WON" if self.world.phase is Phase.WON else "GAME OVER"
            summary = f"Score {self.world.score:,} on wave {self.world.wave}"
            ranking = f"New high score: #{self.rank} of {self.scores.limit}" if self.rank else ""
            return Overlay(title, (summary, ranking, "ENTER to play again    ESC for the title screen"))
        return None

    def draw(self) -> None:
        if self.screen is None or self.renderer is None:
            return
        self.renderer.draw(
            self.screen,
            self.world,
            self.effects,
            best=self.scores.best,
            hud=self.scene is not Scene.TITLE or self.options.demo,
            overlay=self.overlay(),
            toast=self.toast,
        )

    def notify(self, message: str) -> None:
        self.toast = message
        self.toast_time = TOAST_TIME

    def toggle_sound(self) -> None:
        if not self.sounds.available:
            self.notify("No sound: the audio device is unavailable or sound was turned off")
            return
        muted = self.sounds.toggle()
        self.notify("Sound off" if muted else "Sound on")

    def screenshot(self) -> Path | None:
        if self.screen is None:
            return None
        folder = self.options.screenshot_dir or Path.cwd()
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = folder / f"driftrock-{stamp}.png"
        counter = 2
        while target.exists():
            target = folder / f"driftrock-{stamp}-{counter}.png"
            counter += 1
        try:
            folder.mkdir(parents=True, exist_ok=True)
            pygame.image.save(self.screen, str(target))
        except (pygame.error, OSError) as error:
            self.notify(f"Could not save the screenshot: {error}")
            return None
        self.notify(f"Saved {target.name}")
        return target
