import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import pytest

from driftrock.entities import Rock
from driftrock.geometry import ZERO, Vec, regular_outline
from driftrock.rules import ROCK_CLASSES, RockSize
from driftrock.world import World


@pytest.fixture(autouse=True)
def private_home(tmp_path, monkeypatch):
    monkeypatch.setenv("DRIFTROCK_HOME", str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)


def round_rock(position, size=RockSize.LARGE, velocity=ZERO, outline=None):
    shape = outline if outline is not None else regular_outline(ROCK_CLASSES[size].radius, 16)
    return Rock(position=position, velocity=velocity, size=size, outline=shape)


def parked_rock():
    return round_rock(Vec(40.0, 40.0), RockSize.SMALL)


@pytest.fixture
def rock_at():
    return round_rock


@pytest.fixture
def make_world():
    def build(*rocks, rules=None, width=800, height=600, seed=1, parked=True):
        world = World(width, height, rules, seed=seed)
        world.rocks = list(rocks) if rocks or not parked else [parked_rock()]
        world.pending = []
        return world

    return build
