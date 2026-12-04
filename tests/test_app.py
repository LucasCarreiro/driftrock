import json

import pygame
import pytest

from driftrock.app import (
    DEMO_RESTART,
    REPLAY_GUARD,
    STEP,
    TOAST_TIME,
    Game,
    Options,
    Scene,
    controls_from_keys,
)
from driftrock.entities import Rock
from driftrock.geometry import Vec, regular_outline
from driftrock.rules import RockSize, Rules
from driftrock.scores import ScoreBoard
from driftrock.world import Controls, Phase


class Pressed:
    def __init__(self, *keys):
        self.keys = set(keys)

    def __getitem__(self, key):
        return key in self.keys


def ram(game):
    ship = game.world.ship
    game.world.rocks.append(
        Rock(position=ship.position, velocity=Vec(0, 0), size=RockSize.SMALL, outline=regular_outline(13, 12))
    )


@pytest.fixture
def options(tmp_path):
    return Options(
        width=640,
        height=480,
        sound=False,
        seed=5,
        scores_path=tmp_path / "scores.json",
        screenshot_dir=tmp_path / "shots",
        frames=1_000_000,
    )


@pytest.fixture
def game(options):
    current = Game(options)
    current.open()
    yield current
    current.close()


def advance(game, seconds):
    for _ in range(round(seconds / STEP)):
        game.update(STEP)


def test_keys_become_controls():
    assert controls_from_keys(Pressed()) == Controls()
    assert controls_from_keys(Pressed(pygame.K_a, pygame.K_UP, pygame.K_SPACE)) == Controls(
        left=True, thrust=True, fire=True
    )
    assert controls_from_keys(Pressed(pygame.K_RIGHT, pygame.K_RSHIFT)) == Controls(right=True, hyperspace=True)
    assert controls_from_keys(Pressed(pygame.K_s)).hyperspace


def test_a_new_game_opens_on_the_title_screen(options):
    current = Game(options)
    assert current.scene is Scene.TITLE
    assert current.overlay().title == "DRIFTROCK"
    assert not current.sounds.available


def test_the_title_screen_plays_by_itself(game):
    advance(game, 3)
    assert game.world.stats.shots_fired > 0
    game.draw()


def test_enter_starts_a_game_and_escape_quits(game):
    game.press(pygame.K_RETURN)
    assert game.scene is Scene.PLAYING
    assert game.world.wave == 1
    assert game.overlay() is None
    game.press(pygame.K_p)
    game.press(pygame.K_q)
    assert game.scene is Scene.TITLE
    game.press(pygame.K_ESCAPE)
    assert not game.running


def test_the_keyboard_steers_the_ship(game):
    game.press(pygame.K_KP_ENTER)
    game.read_controls = lambda: Controls(fire=True, right=True)
    advance(game, 0.5)
    assert game.world.stats.shots_fired >= 3
    assert game.world.ship.heading > 0


def test_pausing_freezes_the_game(game):
    game.press(pygame.K_RETURN)
    advance(game, 0.2)
    game.press(pygame.K_ESCAPE)
    assert game.scene is Scene.PAUSED
    assert game.overlay().title == "PAUSED"
    positions = [rock.position for rock in game.world.rocks]
    advance(game, 1)
    assert [rock.position for rock in game.world.rocks] == positions
    game.press(pygame.K_p)
    assert game.scene is Scene.PLAYING
    advance(game, 0.2)
    assert [rock.position for rock in game.world.rocks] != positions


def test_game_over_saves_a_high_score(game, options):
    game.options.rules = Rules(lives=1)
    game.press(pygame.K_RETURN)
    game.world.score = 1230
    ram(game)
    game.update(STEP)
    assert game.world.phase is Phase.GAME_OVER
    assert game.scene is Scene.OVER
    assert game.rank == 1
    overlay = game.overlay()
    assert overlay.title == "GAME OVER"
    assert overlay.lines[0] == "Score 1,330 on wave 1"
    assert overlay.lines[1] == "New high score: #1 of 10"
    saved = json.loads(options.scores_path.read_text(encoding="utf-8"))
    assert saved["scores"][0]["score"] == 1330
    assert ScoreBoard(options.scores_path).best == 1330


def test_a_score_of_zero_is_not_saved(game, options):
    game.options.rules = Rules(lives=1)
    game.press(pygame.K_RETURN)
    game.world.score = -100
    ram(game)
    game.update(STEP)
    assert game.scene is Scene.OVER
    assert game.rank is None
    assert not options.scores_path.exists()


def test_enter_after_game_over_waits_a_moment_before_replaying(game):
    game.options.rules = Rules(lives=1)
    game.press(pygame.K_RETURN)
    ram(game)
    game.update(STEP)
    finished = game.world
    game.press(pygame.K_RETURN)
    assert game.world is finished
    advance(game, REPLAY_GUARD + 0.1)
    game.press(pygame.K_RETURN)
    assert game.scene is Scene.PLAYING
    assert game.world is not finished


def test_escape_after_game_over_returns_to_the_title(game):
    game.options.rules = Rules(lives=1)
    game.press(pygame.K_RETURN)
    ram(game)
    game.update(STEP)
    game.press(pygame.K_ESCAPE)
    assert game.scene is Scene.TITLE


def test_winning_shows_its_own_title(game):
    game.options.rules = Rules(waves=1)
    game.press(pygame.K_RETURN)
    game.world.rocks.clear()
    game.update(STEP)
    assert game.scene is Scene.OVER
    assert game.overlay().title == "YOU WON"


def test_the_attract_game_starts_over_after_it_ends(game):
    game.pilot.decide = lambda world: Controls()
    game.world.lives = 1
    ram(game)
    game.update(STEP)
    finished = game.world
    assert finished.is_over
    advance(game, DEMO_RESTART + 0.1)
    assert game.world is not finished
    assert game.scene is Scene.TITLE


def test_demo_mode_ignores_enter(tmp_path, options):
    options.demo = True
    current = Game(options)
    current.open()
    try:
        current.press(pygame.K_RETURN)
        assert current.scene is Scene.TITLE
        assert current.overlay().footer.startswith("DEMO")
        current.draw()
    finally:
        current.close()


def test_screenshots_are_saved_with_unique_names(game, options):
    game.draw()
    first = game.screenshot()
    second = game.screenshot()
    assert first.parent == options.screenshot_dir
    assert first != second
    assert first.read_bytes()[:4] == b"\x89PNG"
    assert game.toast == f"Saved {second.name}"


def test_f12_takes_a_screenshot(game, options):
    game.press(pygame.K_F12)
    assert len(list(options.screenshot_dir.glob("driftrock-*.png"))) == 1


def test_a_failed_screenshot_is_reported(game, options, tmp_path):
    blocker = tmp_path / "blocked"
    blocker.write_text("not a folder", encoding="utf-8")
    game.options.screenshot_dir = blocker
    assert game.screenshot() is None
    assert game.toast.startswith("Could not save the screenshot")


def test_a_screenshot_needs_a_window(options):
    assert Game(options).screenshot() is None


def test_m_reports_when_there_is_no_sound(game):
    game.press(pygame.K_m)
    assert game.toast.startswith("No sound")


def test_m_toggles_sound_when_it_works(options):
    options.sound = True
    current = Game(options)
    current.open()
    try:
        if not current.sounds.available:
            pytest.skip("no audio driver in this environment")
        current.press(pygame.K_m)
        assert current.toast == "Sound off"
        current.press(pygame.K_m)
        assert current.toast == "Sound on"
        current.press(pygame.K_RETURN)
        current.read_controls = lambda: Controls(thrust=True, fire=True)
        advance(current, 0.3)
    finally:
        current.close()


def test_toasts_go_away(game):
    game.notify("hello")
    advance(game, TOAST_TIME - 0.5)
    assert game.toast == "hello"
    advance(game, 0.6)
    assert game.toast is None


def test_a_broken_score_file_is_mentioned_on_start(options):
    options.scores_path.write_text("oops", encoding="utf-8")
    assert "not valid JSON" in Game(options).toast


def test_a_score_that_cannot_be_saved_is_reported(game, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    game.scores = ScoreBoard(blocker / "scores.json")
    game.options.rules = Rules(lives=1)
    game.press(pygame.K_RETURN)
    game.world.score = 500
    ram(game)
    game.update(STEP)
    assert game.toast.startswith("Could not save the score")


def test_frames_process_window_events(game):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN))
    game.frame()
    assert game.scene is Scene.PLAYING
    pygame.event.post(pygame.event.Event(pygame.QUIT))
    game.frame()
    assert not game.running


def test_run_stops_after_the_requested_frames(options):
    options.frames = 90
    current = Game(options)
    assert current.run() == 0
    assert current.frames == 90
    assert current.world.stats.time == pytest.approx(1.5)
