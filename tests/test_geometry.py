import math
import random

import pytest

from driftrock.geometry import (
    ZERO,
    Vec,
    extent,
    ghost_offsets,
    jagged_outline,
    point_in_polygon,
    regular_outline,
    transformed,
    turn_towards,
    wrap,
    wrapped_delta,
    wrapped_distance,
)


def close(a, b, tolerance=1e-9):
    return abs(a.x - b.x) <= tolerance and abs(a.y - b.y) <= tolerance


def test_vector_arithmetic():
    a, b = Vec(1, 2), Vec(3, -4)
    assert a + b == Vec(4, -2)
    assert a - b == Vec(-2, 6)
    assert a * 2 == Vec(2, 4)
    assert 2 * a == Vec(2, 4)
    assert b / 2 == Vec(1.5, -2)
    assert -a == Vec(-1, -2)
    assert a.dot(b) == -5


def test_vector_length_and_normalizing():
    assert Vec(3, 4).length() == 5
    assert Vec(3, 4).length_squared() == 25
    assert close(Vec(3, 4).normalized(), Vec(0.6, 0.8))
    assert ZERO.normalized() == ZERO


def test_clamped_only_shortens_long_vectors():
    assert Vec(3, 4).clamped(10) == Vec(3, 4)
    assert close(Vec(30, 40).clamped(5), Vec(3, 4))
    assert ZERO.clamped(1) == ZERO


def test_rotating_up_by_ninety_degrees_points_right():
    assert close(Vec(0, -1).rotated(90), Vec(1, 0))
    assert close(Vec(0, -1).rotated(180), Vec(0, 1))
    assert close(Vec(0, -1).rotated(-90), Vec(-1, 0))


@pytest.mark.parametrize("degrees", [0, 45, 90, 135, 180, 270, 359])
def test_heading_round_trip(degrees):
    vector = Vec.from_heading(degrees, 5)
    assert math.isclose(vector.length(), 5)
    assert math.isclose(vector.heading(), degrees % 360, abs_tol=1e-9)


def test_heading_zero_is_screen_up():
    assert close(Vec.from_heading(0), Vec(0, -1))
    assert close(Vec.from_heading(90), Vec(1, 0))
    assert Vec(2, 0).heading() == 90
    assert Vec(1, 2).as_tuple() == (1, 2)


def test_wrap_keeps_points_inside_the_field():
    assert wrap(Vec(-5, 610), 800, 600) == Vec(795, 10)
    assert wrap(Vec(805, -1), 800, 600) == Vec(5, 599)
    assert wrap(Vec(400, 300), 800, 600) == Vec(400, 300)


def test_wrapped_delta_takes_the_short_way_across_edges():
    assert wrapped_delta(Vec(5, 300), Vec(795, 300), 800, 600) == Vec(-10, 0)
    assert wrapped_delta(Vec(795, 300), Vec(5, 300), 800, 600) == Vec(10, 0)
    assert wrapped_delta(Vec(400, 10), Vec(400, 590), 800, 600) == Vec(0, -20)
    assert wrapped_delta(Vec(100, 100), Vec(150, 120), 800, 600) == Vec(50, 20)
    assert wrapped_distance(Vec(1, 1), Vec(799, 599), 800, 600) == pytest.approx(math.hypot(2, 2))


@pytest.mark.parametrize(
    "current, target, expected",
    [(350, 10, 20), (10, 350, -20), (0, 90, 90), (90, 0, -90), (0, 0, 0), (0, 180, -180)],
)
def test_turn_towards_picks_the_shortest_turn(current, target, expected):
    assert turn_towards(current, target) == pytest.approx(expected)


def test_point_in_polygon():
    square = [Vec(-1, -1), Vec(1, -1), Vec(1, 1), Vec(-1, 1)]
    assert point_in_polygon(Vec(0, 0), square)
    assert point_in_polygon(Vec(0.9, -0.9), square)
    assert not point_in_polygon(Vec(1.5, 0), square)
    assert not point_in_polygon(Vec(0, -3), square)
    assert not point_in_polygon(Vec(0, 0), [Vec(0, 0), Vec(1, 1)])


def test_point_in_concave_polygon():
    arrow = [Vec(0, -10), Vec(8, 10), Vec(0, 4), Vec(-8, 10)]
    assert point_in_polygon(Vec(0, 0), arrow)
    assert not point_in_polygon(Vec(0, 8), arrow)


def test_jagged_outline_stays_between_its_limits():
    shape = jagged_outline(random.Random(3), 40, corners=12, roughness=0.3)
    assert len(shape) == 12
    for corner in shape:
        assert 40 * 0.7 - 1e-9 <= corner.length() <= 40 + 1e-9
    assert point_in_polygon(ZERO, shape)
    assert extent(shape) <= 40


def test_jagged_outline_is_repeatable_with_a_seed():
    assert jagged_outline(random.Random(5), 20) == jagged_outline(random.Random(5), 20)
    assert jagged_outline(random.Random(5), 20) != jagged_outline(random.Random(6), 20)


@pytest.mark.parametrize("kwargs", [{"corners": 2}, {"roughness": 1.0}, {"roughness": -0.1}])
def test_jagged_outline_rejects_bad_settings(kwargs):
    with pytest.raises(ValueError):
        jagged_outline(random.Random(1), 10, **kwargs)


def test_jagged_outline_rejects_zero_radius():
    with pytest.raises(ValueError):
        jagged_outline(random.Random(1), 0)


def test_regular_outline():
    shape = regular_outline(10, 6)
    assert len(shape) == 6
    assert all(math.isclose(corner.length(), 10) for corner in shape)
    with pytest.raises(ValueError):
        regular_outline(10, 2)


def test_transformed_rotates_then_moves():
    shape = transformed([Vec(0, -10)], 90, Vec(100, 100))
    assert close(shape[0], Vec(110, 100))
    assert extent([]) == 0


def test_ghost_offsets_in_the_middle_is_just_the_original():
    assert ghost_offsets(Vec(400, 300), 30, 800, 600) == [ZERO]


def test_ghost_offsets_near_edges():
    assert set(ghost_offsets(Vec(10, 300), 30, 800, 600)) == {ZERO, Vec(800, 0)}
    assert set(ghost_offsets(Vec(790, 300), 30, 800, 600)) == {ZERO, Vec(-800, 0)}
    assert set(ghost_offsets(Vec(400, 595), 30, 800, 600)) == {ZERO, Vec(0, -600)}
    corner = ghost_offsets(Vec(5, 5), 30, 800, 600)
    assert set(corner) == {ZERO, Vec(800, 0), Vec(0, 600), Vec(800, 600)}
