import pygame
import pytest

from driftrock.effects import Effects
from driftrock.geometry import Vec
from driftrock.render import AMBER, INK, SHIELD, SPACE, Overlay, Renderer, faded
from driftrock.rules import RockSize
from driftrock.world import Event, EventKind

WIDTH, HEIGHT = 800, 600


@pytest.fixture
def canvas():
    pygame.font.init()
    yield pygame.Surface((WIDTH, HEIGHT))
    pygame.font.quit()


@pytest.fixture
def renderer(canvas):
    return Renderer(WIDTH, HEIGHT, seed=1)


def colors_in(surface, box):
    left, top, width, height = box
    return {
        tuple(surface.get_at((x, y)))[:3]
        for x in range(left, left + width)
        for y in range(top, top + height)
    }


def test_faded_blends_towards_the_background():
    assert faded(INK, 0) == SPACE
    assert faded(INK, 1) == INK
    assert faded(INK, 5) == INK
    middle = faded(INK, 0.5)
    assert all(low <= value <= high for value, low, high in zip(middle, SPACE, INK))


def test_rocks_and_the_ship_are_drawn_in_ink(renderer, canvas, make_world, rock_at):
    world = make_world(rock_at(Vec(200, 200)), width=WIDTH, height=HEIGHT)
    renderer.draw(canvas, world, hud=False)
    assert INK in colors_in(canvas, (150, 150, 100, 100))
    assert INK in colors_in(canvas, (385, 280, 30, 40))
    assert INK not in colors_in(canvas, (600, 450, 40, 40))


def test_rocks_crossing_an_edge_show_on_both_sides(renderer, canvas, make_world, rock_at):
    world = make_world(rock_at(Vec(10, 300)), width=WIDTH, height=HEIGHT)
    renderer.draw(canvas, world, hud=False)
    assert INK in colors_in(canvas, (0, 260, 60, 80))
    assert INK in colors_in(canvas, (760, 260, 40, 80))


def test_a_shielded_ship_shows_its_shield(renderer, canvas, make_world):
    world = make_world(width=WIDTH, height=HEIGHT)
    world.ship.shield = 2.0
    renderer.draw(canvas, world, hud=False)
    ring = colors_in(canvas, (370, 270, 60, 60))
    assert any(color[2] > color[0] + 40 for color in ring)
    assert faded(SHIELD, 1.0) == SHIELD


def test_the_flame_flickers_while_thrusting(renderer, canvas, make_world):
    world = make_world(width=WIDTH, height=HEIGHT)
    world.ship.thrusting = True
    renderer.clock = 0.0
    renderer.draw(canvas, world, hud=False)
    flame = colors_in(canvas, (390, 305, 20, 20))
    assert any(color[0] > 200 and color[2] < 120 for color in flame)


def test_effects_and_banners_are_drawn(renderer, canvas, make_world):
    world = make_world(width=WIDTH, height=HEIGHT)
    effects = Effects(WIDTH, HEIGHT, seed=2)
    effects.handle(
        [
            Event(EventKind.ROCK_DESTROYED, position=Vec(600, 450), size=RockSize.LARGE),
            Event(EventKind.SHIP_DESTROYED, position=Vec(200, 450)),
            Event(EventKind.WAVE_STARTED, wave=4),
        ]
    )
    effects.shake = 0.0
    renderer.draw(canvas, world, effects, hud=False)
    assert AMBER in colors_in(canvas, (590, 440, 20, 20))
    assert INK in colors_in(canvas, (180, 430, 40, 40))
    assert AMBER in colors_in(canvas, (300, 140, 200, 60))


def test_the_hud_shows_score_lives_best_and_wave(renderer, canvas, make_world):
    world = make_world(width=WIDTH, height=HEIGHT)
    world.score = 12345
    renderer.draw(canvas, world, best=99999)
    assert INK in colors_in(canvas, (18, 12, 100, 30))
    assert INK in colors_in(canvas, (20, 54, 70, 26))
    assert any(color != SPACE for color in colors_in(canvas, (340, 14, 120, 20)))
    assert any(color != SPACE for color in colors_in(canvas, (700, 12, 90, 20)))


def test_many_lives_are_summed_up(renderer, canvas, make_world):
    world = make_world(width=WIDTH, height=HEIGHT)
    world.lives = 12
    renderer.draw(canvas, world)
    assert INK in colors_in(canvas, (195, 54, 40, 26))


def test_overlays_dim_the_field_and_show_their_text(renderer, canvas, make_world, rock_at):
    world = make_world(rock_at(Vec(400, 120)), width=WIDTH, height=HEIGHT)
    renderer.draw(canvas, world, hud=False, overlay=Overlay("PAUSED", ("Resume", "Quit"), footer="DEMO"))
    assert INK in colors_in(canvas, (300, 190, 200, 60))
    assert AMBER in colors_in(canvas, (320, 230, 160, 70))
    assert any(color != SPACE for color in colors_in(canvas, (360, 530, 80, 20)))
    assert INK not in colors_in(canvas, (360, 60, 80, 120))


def test_an_overlay_without_backdrop_keeps_the_field_bright(renderer, canvas, make_world, rock_at):
    world = make_world(rock_at(Vec(400, 120)), width=WIDTH, height=HEIGHT)
    renderer.draw(canvas, world, hud=False, overlay=Overlay("", backdrop=False))
    assert INK in colors_in(canvas, (360, 60, 80, 120))


def test_banners_stay_hidden_behind_a_dimmed_overlay(renderer, canvas, make_world):
    world = make_world(width=WIDTH, height=HEIGHT)
    effects = Effects(WIDTH, HEIGHT, seed=2)
    effects.announce("WAVE 9")
    renderer.draw(canvas, world, effects, hud=False, overlay=Overlay("TITLE"))
    assert AMBER not in colors_in(canvas, (300, 140, 200, 60))
    renderer.draw(canvas, world, effects, hud=False, overlay=Overlay("", backdrop=False))
    assert AMBER in colors_in(canvas, (300, 140, 200, 60))


def test_text_shrinks_with_small_windows(canvas):
    roomy = Renderer(960, 720)
    cramped = Renderer(480, 360)
    assert cramped.huge.get_height() < roomy.huge.get_height()
    assert cramped.small.size("Fire  SPACE      Hyperspace  DOWN, S or SHIFT")[0] < 480


def test_toasts_appear_at_the_bottom(renderer, canvas, make_world):
    world = make_world(width=WIDTH, height=HEIGHT)
    renderer.draw(canvas, world, hud=False, toast="Saved picture.png")
    assert any(color != SPACE and color[0] > 80 for color in colors_in(canvas, (330, 562, 140, 20)))


def test_stars_twinkle(renderer, canvas, make_world):
    world = make_world(parked=False, width=WIDTH, height=HEIGHT)
    world.ship = None
    renderer.draw(canvas, world, hud=False)
    before = pygame.image.tobytes(canvas, "RGB")
    renderer.tick(0.7)
    renderer.draw(canvas, world, hud=False)
    assert pygame.image.tobytes(canvas, "RGB") != before
