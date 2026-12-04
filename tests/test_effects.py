import pytest

from driftrock.effects import SHAKE_REACH, SPARKS_PER_ROCK, Effects
from driftrock.geometry import ZERO, Vec
from driftrock.rules import RockSize
from driftrock.world import Event, EventKind


@pytest.fixture
def effects():
    return Effects(800, 600, seed=1)


@pytest.mark.parametrize("size", list(RockSize))
def test_a_broken_rock_throws_sparks(effects, size):
    effects.handle([Event(EventKind.ROCK_DESTROYED, position=Vec(100, 100), size=size)])
    assert len(effects.sparks) == SPARKS_PER_ROCK[size]
    assert all(spark.position == Vec(100, 100) for spark in effects.sparks)


def test_a_lost_ship_breaks_into_shards_and_shakes_the_screen(effects):
    effects.handle([Event(EventKind.SHIP_DESTROYED, position=Vec(400, 300), heading=45)])
    assert len(effects.shards) == 4
    assert effects.sparks
    assert effects.shake > 0
    start, end = effects.shards[0].ends()
    assert start != end


def test_hyperspace_sparkles_at_both_ends(effects):
    effects.handle([Event(EventKind.HYPERSPACE, origin=Vec(10, 10), position=Vec(500, 500))])
    places = {spark.position for spark in effects.sparks}
    assert places == {Vec(10, 10), Vec(500, 500)}


def test_banners(effects):
    effects.handle([Event(EventKind.WAVE_STARTED, wave=3)])
    assert effects.banner.text == "WAVE 3"
    effects.handle([Event(EventKind.EXTRA_LIFE)])
    assert effects.banner.text == "EXTRA SHIP"
    effects.handle([Event(EventKind.SHOT, position=Vec(1, 1))])
    assert effects.banner.text == "EXTRA SHIP"


def test_everything_fades_out(effects):
    effects.handle(
        [
            Event(EventKind.ROCK_DESTROYED, position=Vec(100, 100), size=RockSize.LARGE),
            Event(EventKind.SHIP_DESTROYED, position=Vec(400, 300)),
            Event(EventKind.WAVE_STARTED, wave=2),
        ]
    )
    effects.update(0.1)
    assert effects.sparks and effects.shards and effects.banner
    assert 0 < effects.banner.glow <= 1
    assert all(0 < spark.glow <= 1 for spark in effects.sparks)
    for _ in range(40):
        effects.update(0.1)
    assert effects.sparks == []
    assert effects.shards == []
    assert effects.banner is None
    assert effects.shake == 0


def test_sparks_move_and_wrap(effects):
    effects.burst(Vec(799, 300), 30, 200.0, Vec(400, 0))
    effects.update(0.05)
    assert all(0 <= spark.position.x < 800 for spark in effects.sparks)
    assert any(spark.position.x < 100 for spark in effects.sparks)


def test_shards_spin(effects):
    effects.wreck(Vec(400, 300), 0.0, ZERO)
    angles = [shard.angle for shard in effects.shards]
    effects.update(0.1)
    assert [shard.angle for shard in effects.shards] != angles


def test_shake_offset(effects):
    assert effects.offset() == ZERO
    effects.shake = 0.45
    offset = effects.offset()
    assert abs(offset.x) <= SHAKE_REACH and abs(offset.y) <= SHAKE_REACH
