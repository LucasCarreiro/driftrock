import random
from array import array

import pygame
import pytest

from driftrock.geometry import Vec
from driftrock.rules import RockSize
from driftrock.sound import (
    PEAK,
    RATE,
    SoundBank,
    joined,
    library,
    rumble,
    silence,
    sound_for,
    stereo,
    sweep,
)
from driftrock.world import Event, EventKind


@pytest.mark.parametrize("shape", ["square", "sine", "saw"])
def test_sweeps_have_the_right_length_and_loudness(shape):
    samples = sweep(400, 800, 0.1, volume=0.5, shape=shape, curve=0.0)
    assert len(samples) == round(0.1 * RATE)
    assert max(abs(value) for value in samples) == pytest.approx(0.5 * PEAK, abs=2)


def test_a_fading_sweep_ends_quietly():
    samples = sweep(400, 400, 0.2, volume=1.0, curve=2.0)
    assert max(abs(value) for value in samples[-50:]) < PEAK * 0.01


@pytest.mark.parametrize(
    "call",
    [
        lambda: sweep(400, 400, 0.1, shape="triangle"),
        lambda: sweep(400, 400, 0.1, volume=1.5),
        lambda: sweep(400, 400, 0.0),
        lambda: rumble(0.1, 0.5, random.Random(1), smoothing=0.0),
    ],
)
def test_bad_sound_settings_are_rejected(call):
    with pytest.raises(ValueError):
        call()


def test_rumble_is_repeatable_noise():
    first = rumble(0.1, 0.5, random.Random(4))
    assert first == rumble(0.1, 0.5, random.Random(4))
    assert first != rumble(0.1, 0.5, random.Random(5))
    assert max(abs(value) for value in first) == pytest.approx(0.5 * PEAK, abs=2)


def test_silence_joining_and_stereo():
    quiet = silence(0.01)
    assert set(quiet) == {0}
    assert len(joined(quiet, array("h", [1, 2]))) == len(quiet) + 2
    assert stereo(array("h", [1, -2, 3])) == array("h", [1, 1, -2, -2, 3, 3])


def test_the_library_has_every_sound():
    sounds = library(rate=8000)
    assert set(sounds) == {"shot", "bang-1", "bang-2", "bang-3", "ship", "thrust", "jump", "life", "wave"}
    assert all(len(samples) > 0 for samples in sounds.values())
    assert len(sounds["bang-3"]) > len(sounds["bang-1"])


@pytest.mark.parametrize(
    "event, name",
    [
        (Event(EventKind.SHOT), "shot"),
        (Event(EventKind.ROCK_DESTROYED, size=RockSize.LARGE), "bang-3"),
        (Event(EventKind.ROCK_DESTROYED, size=RockSize.SMALL), "bang-1"),
        (Event(EventKind.SHIP_DESTROYED), "ship"),
        (Event(EventKind.HYPERSPACE), "jump"),
        (Event(EventKind.EXTRA_LIFE), "life"),
        (Event(EventKind.WAVE_STARTED, wave=2), "wave"),
        (Event(EventKind.GAME_OVER), None),
    ],
)
def test_events_pick_their_sound(event, name):
    assert sound_for(event) == name


def test_a_disabled_bank_stays_silent():
    bank = SoundBank(enabled=False)
    assert not bank.available
    assert not bank.active
    bank.play("shot")
    bank.react([Event(EventKind.SHOT, position=Vec(1, 1))])
    bank.engine(True)
    bank.engine(False)
    assert bank.toggle() is True
    bank.stop()


@pytest.fixture
def mixer():
    yield
    pygame.mixer.quit()


def test_a_working_mixer_plays_the_synthesized_sounds(mixer):
    bank = SoundBank()
    if not bank.available:
        pytest.skip("no audio driver in this environment")
    assert set(bank.sounds) == set(library(rate=8000))
    bank.react([Event(EventKind.SHOT), Event(EventKind.ROCK_DESTROYED, size=RockSize.MEDIUM)])
    bank.engine(True)
    bank.engine(True)
    bank.engine(False)
    assert bank.toggle() is True
    assert not bank.active
    bank.play("shot")
    assert bank.toggle() is False
    bank.stop()
