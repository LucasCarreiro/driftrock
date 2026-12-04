import pytest

from driftrock.autopilot import Autopilot, intercept
from driftrock.geometry import Vec
from driftrock.rules import RockSize, Rules
from driftrock.world import IDLE, Controls, World


def test_a_still_target_is_aimed_at_directly():
    assert intercept(Vec(100, 0), Vec(0, 0), 500) == Vec(100, 0)


def test_a_moving_target_is_led():
    aim = intercept(Vec(0, -200), Vec(100, 0), 500)
    assert aim.x > 0
    time = aim.length() / 500
    assert aim.x == pytest.approx(100 * time)
    assert aim.y == pytest.approx(-200)


def test_a_target_that_outruns_the_shot_cannot_be_hit():
    assert intercept(Vec(100, 0), Vec(800, 0), 500) is None


def test_a_target_as_fast_as_the_shot_is_handled():
    aim = intercept(Vec(0, -100), Vec(0, 500), 500)
    assert aim is not None
    assert aim.y == pytest.approx(-50)
    assert intercept(Vec(0, -100), Vec(0, -500), 500) is None
    assert intercept(Vec(0, 0), Vec(500, 0), 500) is None


def test_nothing_to_do_without_a_ship(make_world):
    world = make_world()
    world.ship = None
    assert Autopilot().decide(world) == IDLE


def test_nothing_to_do_without_rocks(make_world):
    world = make_world(parked=False)
    assert Autopilot().decide(world) == IDLE


def test_turns_towards_a_rock_on_the_right(make_world, rock_at):
    world = make_world(rock_at(Vec(600, 300), RockSize.SMALL))
    controls = Autopilot().decide(world)
    assert controls.right and not controls.left
    assert not controls.fire


def test_turns_towards_a_rock_on_the_left(make_world, rock_at):
    world = make_world(rock_at(Vec(200, 300), RockSize.SMALL))
    controls = Autopilot().decide(world)
    assert controls.left and not controls.right


def test_fires_when_lined_up_and_in_range(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 100), RockSize.SMALL))
    assert Autopilot().decide(world) == Controls(fire=True)


def test_flies_closer_instead_of_firing_at_a_rock_out_of_range(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 100), RockSize.SMALL), rules=Rules(shot_life=0.2))
    assert Autopilot().decide(world) == Controls(thrust=True)


def test_does_not_speed_up_forever_while_approaching(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 100), RockSize.SMALL), rules=Rules(shot_life=0.2))
    world.ship.velocity = Vec(0, -200)
    assert Autopilot().decide(world).thrust is False


def test_hunts_down_a_rock_that_drifts_out_of_reach():
    world = World(960, 720, seed=1)
    world.rocks = world.rocks[:1]
    rock = world.rocks[0]
    rock.position = Vec(world.ship.position.x - 470, 100)
    rock.velocity = Vec(0, 114)
    pilot = Autopilot()
    for _ in range(60 * 60):
        world.step(1 / 60, pilot.decide(world))
        if world.wave > 1:
            break
    assert world.wave == 2


def test_jumps_away_from_a_rock_about_to_hit(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 245), velocity=Vec(0, 80)))
    assert Autopilot().decide(world) == Controls(hyperspace=True)


def test_keeps_shooting_when_hyperspace_is_recharging(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 245), velocity=Vec(0, 80)))
    world.step(0.0, Controls(hyperspace=True))
    world.ship.position = Vec(400, 300)
    assert not world.can_jump
    assert Autopilot().decide(world).hyperspace is False


def test_trusts_the_shield(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 245), velocity=Vec(0, 80)))
    world.ship.shield = 2.0
    assert Autopilot().decide(world).hyperspace is False


def test_prefers_the_target_it_is_already_facing(make_world, rock_at):
    ahead = rock_at(Vec(400, 120), RockSize.SMALL)
    behind = rock_at(Vec(400, 450), RockSize.SMALL)
    world = make_world(ahead, behind)
    pilot = Autopilot()
    aim = pilot.best_aim(world, world.ship)
    assert aim == pilot.aim_at(world, world.ship, ahead)


def test_the_autopilot_clears_the_first_wave():
    world = World(seed=5)
    pilot = Autopilot()
    for _ in range(60 * 60):
        world.step(1 / 60, pilot.decide(world))
        if world.wave > 1:
            break
    assert world.wave == 2
    assert world.score > 0
