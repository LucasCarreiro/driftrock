import pytest

from driftrock.rules import ROCK_CLASSES, RockSize, Rules


def test_rock_sizes_split_into_the_next_size_down():
    assert RockSize.LARGE.smaller is RockSize.MEDIUM
    assert RockSize.MEDIUM.smaller is RockSize.SMALL
    assert RockSize.SMALL.smaller is None
    assert RockSize.LARGE.label == "large"


def test_smaller_rocks_are_worth_more_and_move_faster():
    large, medium, small = (ROCK_CLASSES[size] for size in (RockSize.LARGE, RockSize.MEDIUM, RockSize.SMALL))
    assert large.radius > medium.radius > small.radius
    assert large.points < medium.points < small.points
    assert large.max_speed < medium.max_speed < small.max_speed


def test_waves_grow_until_the_cap():
    rules = Rules()
    assert rules.rocks_in_wave(1) == 4
    assert rules.rocks_in_wave(3) == 6
    assert rules.rocks_in_wave(50) == 11
    assert rules.rocks_in_wave(0) == 4


def test_rocks_speed_up_until_the_cap():
    rules = Rules()
    assert rules.speed_factor(1) == 1.0
    assert rules.speed_factor(2) == pytest.approx(1.08)
    assert rules.speed_factor(40) == pytest.approx(1.6)


@pytest.mark.parametrize(
    "settings, message",
    [
        ({"lives": 0}, "lives"),
        ({"start_wave": 0}, "starting wave"),
        ({"waves": -1}, "waves"),
        ({"start_wave": 5, "waves": 3}, "comes before"),
        ({"max_shots": 0}, "shot"),
        ({"first_wave_rocks": 0}, "rock"),
        ({"first_wave_rocks": 5, "most_rocks": 4}, "cap"),
        ({"extra_life_every": -1}, "extra_life_every"),
        ({"hyperspace_tries": 0}, "hyperspace"),
    ],
)
def test_invalid_rules_are_rejected(settings, message):
    with pytest.raises(ValueError, match=message):
        Rules(**settings)


def test_a_finite_game_can_start_on_its_last_wave():
    assert Rules(start_wave=3, waves=3).waves == 3
