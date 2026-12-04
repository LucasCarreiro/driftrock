import pytest

from driftrock.rules import Rules
from driftrock.simulation import clock, describe, simulate
from driftrock.world import Controls


class Kamikaze:
    def decide(self, world):
        return Controls(thrust=True, right=True)


def test_a_short_simulation_stops_at_the_time_limit():
    summary = simulate(10, seed=3)
    assert summary.outcome == "time limit"
    assert summary.steps == 600
    assert summary.played == pytest.approx(10)
    assert summary.shots_fired > 0


def test_simulations_are_repeatable():
    assert simulate(20, seed=8) == simulate(20, seed=8)


def test_a_reckless_pilot_runs_out_of_ships():
    summary = simulate(900, seed=2, rules=Rules(lives=1), pilot=Kamikaze())
    assert summary.outcome == "game over"
    assert summary.lives == 0
    assert summary.ships_lost == 1
    assert summary.steps < 900 * 60


def test_the_autopilot_can_win_a_short_game():
    summary = simulate(300, seed=4, rules=Rules(waves=1))
    assert summary.outcome == "won"
    assert summary.rocks == {"large": 4, "medium": 8, "small": 16}
    assert summary.rocks_destroyed == 28
    assert summary.score == 4 * 20 + 8 * 50 + 16 * 100


def test_the_summary_as_a_dict():
    data = simulate(5, seed=1).as_dict()
    assert data["seed"] == 1
    assert data["steps"] == 300
    assert data["outcome"] == "time limit"
    assert set(data) >= {"score", "wave", "lives", "accuracy", "rocks", "rocks_destroyed", "jumps"}
    assert 0 <= data["accuracy"] <= 1


def test_zero_seconds_is_rejected():
    with pytest.raises(ValueError):
        simulate(0, seed=1)


@pytest.mark.parametrize("seconds, text", [(0, "0:00"), (59.6, "1:00"), (125, "2:05"), (3725, "1:02:05")])
def test_clock(seconds, text):
    assert clock(seconds) == text


def test_describe_tells_how_the_game_went():
    text = describe(simulate(300, seed=4, rules=Rules(waves=1)))
    assert "Result      won after" in text
    assert "Rocks       28 destroyed (large 4 · medium 8 · small 16)" in text
    assert "% hit" in text
    lost = describe(simulate(900, seed=2, rules=Rules(lives=1), pilot=Kamikaze()))
    assert "game over after" in lost
    limited = describe(simulate(2, seed=2))
    assert "still flying when the 0:02 limit ran out" in limited
