import math

import pytest

from driftrock.entities import SHIP_NOSE, Shot
from driftrock.geometry import ZERO, Vec, wrapped_distance
from driftrock.rules import ROCK_CLASSES, RockSize, Rules
from driftrock.world import IDLE, Controls, EventKind, Phase, World

STEP = 1 / 60


def kinds(events):
    return [event.kind for event in events]


def run(world, seconds, controls=IDLE):
    events = []
    for _ in range(round(seconds / STEP)):
        events.extend(world.step(STEP, controls))
    return events


def test_a_new_world_starts_the_first_wave_far_from_the_ship():
    world = World(960, 720, seed=4)
    assert world.ship is not None
    assert world.ship.position == Vec(480, 360)
    assert world.wave == 1
    assert world.lives == 3
    assert world.score == 0
    assert world.phase is Phase.PLAYING
    assert len(world.rocks) == 4
    assert all(rock.size is RockSize.LARGE for rock in world.rocks)
    for rock in world.rocks:
        assert wrapped_distance(rock.position, world.ship.position, 960, 720) >= 220
        assert rock.velocity.length() > 0


def test_the_wave_announcement_arrives_with_the_first_step():
    world = World(seed=1)
    first = world.step(STEP)
    assert kinds(first) == [EventKind.WAVE_STARTED]
    assert first[0].wave == 1
    assert EventKind.WAVE_STARTED not in kinds(world.step(STEP))


def test_starting_on_a_later_wave_brings_more_and_faster_rocks():
    world = World(seed=2, rules=Rules(start_wave=4))
    assert world.wave == 4
    assert len(world.rocks) == 7
    top = ROCK_CLASSES[RockSize.LARGE].max_speed * Rules().speed_factor(4)
    assert all(rock.velocity.length() <= top + 1e-9 for rock in world.rocks)


def test_the_same_seed_gives_the_same_game():
    first, second = World(seed=9), World(seed=9)
    assert [rock.position for rock in first.rocks] == [rock.position for rock in second.rocks]
    assert [rock.outline for rock in first.rocks] == [rock.outline for rock in second.rocks]
    assert [rock.position for rock in World(seed=10).rocks] != [rock.position for rock in first.rocks]


def test_rocks_keep_away_from_the_ship_on_a_small_field():
    world = World(200, 200, seed=3)
    for rock in world.rocks:
        assert wrapped_distance(rock.position, world.ship.position, 200, 200) >= 80 - 1e-9


def test_tiny_fields_and_negative_time_are_rejected():
    with pytest.raises(ValueError):
        World(100, 600)
    with pytest.raises(ValueError):
        World(seed=1).step(-0.1)


def test_turning(make_world):
    world = make_world()
    world.step(STEP, Controls(right=True))
    assert world.ship.heading == pytest.approx(270 * STEP)
    world.step(STEP, Controls(left=True))
    world.step(STEP, Controls(left=True))
    assert world.ship.heading == pytest.approx(360 - 270 * STEP)
    before = world.ship.heading
    world.step(STEP, Controls(left=True, right=True))
    assert world.ship.heading == pytest.approx(before)


def test_thrust_pushes_the_ship_where_it_points(make_world):
    world = make_world()
    world.ship.heading = 90
    run(world, 0.5, Controls(thrust=True))
    assert world.ship.thrusting
    assert world.ship.velocity.x > 100
    assert abs(world.ship.velocity.y) < 1e-6
    assert world.ship.position.x > 400


def test_coasting_slows_down_but_never_stops_instantly(make_world):
    world = make_world()
    world.ship.velocity = Vec(200, 0)
    world.step(STEP)
    assert not world.ship.thrusting
    assert 190 < world.ship.velocity.x < 200
    run(world, 3)
    assert 0 < world.ship.velocity.x < 60


def test_speed_is_capped(make_world):
    world = make_world(rules=Rules(drag=0.0, max_speed=300))
    run(world, 5, Controls(thrust=True))
    assert world.ship.velocity.length() == pytest.approx(300)


def test_the_ship_wraps_around_the_edges(make_world):
    world = make_world()
    world.ship.position = Vec(799, 300)
    world.ship.velocity = Vec(240, 0)
    world.step(STEP)
    assert world.ship.position.x == pytest.approx(3, abs=0.1)


def test_firing_launches_a_shot_from_the_nose(make_world):
    world = make_world()
    world.ship.heading = 90
    world.ship.velocity = Vec(0, 60)
    events = world.step(0.0, Controls(fire=True))
    assert kinds(events) == [EventKind.SHOT]
    [shot] = world.shots
    assert shot.position.x == pytest.approx(400 + SHIP_NOSE)
    assert shot.velocity.x == pytest.approx(world.rules.shot_speed)
    assert shot.velocity.y == pytest.approx(60 * math.exp(0))
    assert world.stats.shots_fired == 1


def test_holding_fire_respects_the_reload_time(make_world):
    world = make_world(rules=Rules(fire_interval=0.25, max_shots=20, shot_life=5))
    run(world, 1, Controls(fire=True))
    assert len(world.shots) == 4


def test_only_a_few_shots_fly_at_once(make_world):
    world = make_world(rules=Rules(fire_interval=0.0, max_shots=3, shot_life=5))
    run(world, 0.5, Controls(fire=True))
    assert len(world.shots) == 3
    assert world.stats.shots_fired == 3


def test_shots_fade_out_after_their_life(make_world):
    world = make_world()
    world.shots = [Shot(position=Vec(400, 500), velocity=Vec(100, 0), life=0.1)]
    run(world, 0.05)
    assert len(world.shots) == 1
    run(world, 0.1)
    assert world.shots == []


def test_shots_wrap_around_the_edges(make_world):
    world = make_world()
    world.shots = [Shot(position=Vec(400, 2), velocity=Vec(0, -240), life=1)]
    world.step(STEP)
    assert world.shots[0].position.y == pytest.approx(598)


def test_hitting_a_large_rock_splits_it_into_two_medium_rocks(make_world, rock_at):
    target = rock_at(Vec(400, 100))
    world = make_world(target)
    world.shots = [Shot(position=Vec(400, 130), velocity=Vec(0, -500), life=1)]
    events = world.step(STEP)
    assert EventKind.ROCK_DESTROYED in kinds(events)
    assert world.shots == []
    assert target not in world.rocks
    assert sorted(rock.size for rock in world.rocks) == [RockSize.MEDIUM, RockSize.MEDIUM]
    assert all(rock.position == target.position for rock in world.rocks)
    assert world.score == 20
    assert world.stats.shots_hit == 1
    assert world.stats.rocks[RockSize.LARGE] == 1


def test_medium_rocks_split_into_small_ones_and_small_ones_vanish(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 100), RockSize.MEDIUM))
    world.shots = [Shot(position=Vec(400, 105), velocity=Vec(0, -500), life=1)]
    world.step(STEP)
    assert sorted(rock.size for rock in world.rocks) == [RockSize.SMALL, RockSize.SMALL]
    assert world.score == 50
    world.rocks = [rock_at(Vec(400, 100), RockSize.SMALL), rock_at(Vec(40, 40), RockSize.SMALL)]
    world.shots = [Shot(position=Vec(400, 102), velocity=Vec(0, -500), life=1)]
    events = world.step(STEP)
    assert len(world.rocks) == 1
    assert world.score == 150
    [destroyed] = [event for event in events if event.kind is EventKind.ROCK_DESTROYED]
    assert destroyed.size is RockSize.SMALL
    assert destroyed.points == 100


def test_pieces_fly_off_to_both_sides_of_the_shot(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 100)))
    world.shots = [Shot(position=Vec(400, 130), velocity=Vec(0, -500), life=1)]
    world.step(STEP)
    course = Vec(0, -1)
    sides = []
    for piece in world.rocks:
        direction = piece.velocity.normalized()
        assert abs(direction.dot(course)) <= math.cos(math.radians(55)) + 1e-9
        sides.append(math.copysign(1, course.x * direction.y - course.y * direction.x))
        kind = ROCK_CLASSES[RockSize.MEDIUM]
        assert kind.min_speed - 1e-9 <= piece.velocity.length() <= kind.max_speed + 1e-9
    assert sorted(sides) == [-1, 1]


def test_pieces_carry_some_of_the_parent_rock_speed(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 100), velocity=Vec(0, 0)), rules=Rules(inherit_velocity=1.0))
    parent = world.rocks[0]
    parent.velocity = Vec(1000, 0)
    world.shots = [Shot(position=Vec(400, 100), velocity=Vec(0, 0.001), life=1)]
    world.step(0.0)
    assert all(piece.velocity.x > 800 for piece in world.rocks)


def test_hits_follow_the_jagged_outline_not_a_circle(make_world, rock_at):
    sliver = (Vec(0, -48), Vec(10, 0), Vec(0, 48), Vec(-10, 0))
    world = make_world(rock_at(Vec(400, 100), outline=sliver))
    world.shots = [Shot(position=Vec(430, 100), velocity=Vec(0, 0.001), life=1)]
    world.step(0.0)
    assert len(world.rocks) == 1
    assert len(world.shots) == 1
    world.shots = [Shot(position=Vec(405, 100), velocity=Vec(0, 0.001), life=1)]
    world.step(0.0)
    assert world.shots == []
    assert world.score == 20


def test_rotated_rocks_are_hit_where_they_are_drawn(make_world, rock_at):
    sliver = (Vec(0, -48), Vec(10, 0), Vec(0, 48), Vec(-10, 0))
    rock = rock_at(Vec(400, 100), outline=sliver)
    rock.angle = 90
    world = make_world(rock)
    world.shots = [Shot(position=Vec(430, 100), velocity=Vec(0, 0.001), life=1)]
    world.step(0.0)
    assert world.shots == []


def test_shots_hit_rocks_across_the_edge(make_world, rock_at):
    world = make_world(rock_at(Vec(5, 300), RockSize.SMALL), rock_at(Vec(400, 40), RockSize.SMALL))
    world.shots = [Shot(position=Vec(795, 300), velocity=Vec(0, 0.001), life=1)]
    world.step(0.0)
    assert world.shots == []
    assert world.score == 100


def test_fast_shots_cannot_skip_over_small_rocks(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 100), RockSize.SMALL), rock_at(Vec(40, 40), RockSize.SMALL))
    world.shots = [Shot(position=Vec(400, 125), velocity=Vec(0, -3000), life=1)]
    world.step(STEP)
    assert world.shots == []
    assert world.stats.rocks[RockSize.SMALL] == 1


def test_extra_ships_are_awarded_at_each_threshold(make_world, rock_at):
    world = make_world(rules=Rules(extra_life_every=100))
    for expected_lives in (4, 5):
        world.rocks = [rock_at(Vec(400, 100), RockSize.SMALL), rock_at(Vec(40, 40), RockSize.SMALL)]
        world.shots = [Shot(position=Vec(400, 100), velocity=Vec(0, -1), life=1)]
        events = world.step(0.0)
        assert EventKind.EXTRA_LIFE in kinds(events)
        assert world.lives == expected_lives


def test_extra_ships_can_be_turned_off(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 100), RockSize.SMALL), parked=False, rules=Rules(extra_life_every=0))
    world.score = 99_900
    world.shots = [Shot(position=Vec(400, 100), velocity=Vec(0, -1), life=1)]
    world.step(0.0)
    assert world.score == 100_000
    assert world.lives == 3


def test_crashing_into_a_rock_costs_a_ship_and_breaks_the_rock(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 330)), rock_at(Vec(40, 40), RockSize.SMALL))
    events = world.step(STEP)
    assert kinds(events)[:2] == [EventKind.SHIP_DESTROYED, EventKind.ROCK_DESTROYED]
    assert world.ship is None
    assert world.lives == 2
    assert world.phase is Phase.RESPAWNING
    assert world.score == 20
    assert world.stats.ships_lost == 1
    assert sum(rock.size is RockSize.MEDIUM for rock in world.rocks) == 2


def test_a_shield_protects_the_ship(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 300)))
    world.ship.shield = 1.0
    run(world, 0.5)
    assert world.ship is not None
    assert world.ship.shield == pytest.approx(0.5)


def test_a_near_miss_inside_the_bounding_circle_is_not_a_crash(make_world, rock_at):
    sliver = (Vec(0, -48), Vec(5, 0), Vec(0, 48), Vec(-5, 0))
    world = make_world(rock_at(Vec(440, 300), outline=sliver))
    world.step(STEP)
    assert world.ship is not None


def test_a_rock_tip_poking_into_the_hull_is_a_crash(make_world, rock_at):
    spike = (Vec(0, -48), Vec(5, 0), Vec(0, 48), Vec(-5, 6), Vec(-30, 5), Vec(-30, 3), Vec(-5, 2))
    world = make_world(rock_at(Vec(430, 300), outline=spike))
    world.step(0.0)
    assert world.ship is None


def test_crashes_happen_across_the_edge(make_world, rock_at):
    world = make_world(rock_at(Vec(795, 300), RockSize.SMALL), rock_at(Vec(400, 40), RockSize.SMALL))
    world.ship.position = Vec(3, 300)
    world.step(0.0)
    assert world.ship is None


def test_the_ship_comes_back_at_the_center_with_a_shield(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 315), RockSize.SMALL), rock_at(Vec(40, 40), RockSize.SMALL))
    world.step(STEP)
    assert world.ship is None
    events = run(world, 1.9)
    assert world.ship is None
    events += run(world, 0.2)
    assert EventKind.SHIP_RESPAWNED in kinds(events)
    assert world.ship.position == world.center
    assert world.ship.velocity == ZERO
    assert world.ship.shield == pytest.approx(world.rules.respawn_shield, abs=0.2)
    assert world.phase is Phase.PLAYING


def test_respawning_waits_for_a_clear_center_but_not_forever(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 315), RockSize.SMALL), rock_at(Vec(40, 40), RockSize.SMALL))
    world.step(STEP)
    assert world.ship is None
    world.rocks.append(rock_at(Vec(400, 360), RockSize.SMALL))
    run(world, 4)
    assert world.ship is None
    run(world, 3.5)
    assert world.ship is not None
    assert world.ship.shielded


def test_losing_the_last_ship_ends_the_game(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 300)), rules=Rules(lives=1))
    events = world.step(STEP)
    assert EventKind.GAME_OVER in kinds(events)
    assert world.phase is Phase.GAME_OVER
    assert world.is_over
    assert world.lives == 0
    assert not world.can_jump
    run(world, 1, Controls(fire=True))
    assert world.shots == []
    assert world.ship is None


def test_drifting_rocks_keep_moving_after_the_game_ends(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 300)), rules=Rules(lives=1))
    world.step(STEP)
    world.rocks[0].velocity = Vec(50, 0)
    start = world.rocks[0].position
    run(world, 1)
    assert world.rocks[0].position.x == pytest.approx(start.x + 50)


def test_an_extra_ship_earned_by_the_crash_keeps_the_game_going(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 300)), rules=Rules(lives=1, extra_life_every=20))
    world.step(STEP)
    assert world.phase is Phase.RESPAWNING
    assert world.lives == 1


def test_clearing_a_wave_starts_a_bigger_one_after_a_pause(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 100), RockSize.SMALL), parked=False)
    world.shots = [Shot(position=Vec(400, 100), velocity=Vec(0, -1), life=1)]
    events = world.step(STEP)
    assert EventKind.WAVE_CLEARED in kinds(events)
    assert world.phase is Phase.WAVE_CLEAR
    events = run(world, 1.5)
    assert world.rocks == []
    events += run(world, 0.6)
    assert EventKind.WAVE_STARTED in kinds(events)
    assert world.wave == 2
    assert len(world.rocks) == 5
    assert world.phase is Phase.PLAYING


def test_clearing_the_last_wave_wins_the_game(make_world, rock_at):
    world = make_world(rock_at(Vec(400, 100), RockSize.SMALL), parked=False, rules=Rules(waves=1))
    world.shots = [Shot(position=Vec(400, 100), velocity=Vec(0, -1), life=1)]
    events = world.step(STEP)
    assert kinds(events)[-2:] == [EventKind.WAVE_CLEARED, EventKind.WON]
    assert world.phase is Phase.WON
    assert world.is_over


def test_hyperspace_moves_the_ship_and_needs_to_recharge(make_world):
    world = make_world()
    world.ship.velocity = Vec(100, 0)
    assert world.can_jump
    events = world.step(STEP, Controls(hyperspace=True))
    [jump] = [event for event in events if event.kind is EventKind.HYPERSPACE]
    assert jump.origin.x == pytest.approx(400 + 100 * STEP, abs=0.1)
    assert jump.position == world.ship.position
    assert world.ship.velocity == ZERO
    assert not world.can_jump
    landed = world.ship.position
    world.step(STEP, Controls(hyperspace=True))
    assert world.ship.position == landed
    run(world, 1.3)
    assert world.can_jump
    assert world.stats.jumps == 1


class Planned:
    def __init__(self, values):
        self.values = list(values)

    def uniform(self, low, high):
        return self.values.pop(0)


def test_hyperspace_lands_on_the_calmest_of_its_tries(make_world, rock_at):
    world = make_world(rock_at(Vec(100, 100)))
    world.rng = Planned([110, 110, 700, 500, 300, 200])
    world.step(0.0, Controls(hyperspace=True))
    assert world.ship.position == Vec(700, 500)


def test_accuracy_stats(make_world):
    world = make_world()
    assert world.stats.accuracy == 0.0
    world.stats.shots_fired = 4
    world.stats.shots_hit = 1
    assert world.stats.accuracy == 0.25
    world.stats.rocks[RockSize.SMALL] = 3
    assert world.stats.rocks_destroyed == 3


def test_shot_range():
    world = World(seed=1, rules=Rules(shot_speed=500, shot_life=1.5))
    assert world.shot_range == 750
