import json
import os
import subprocess
import sys

import pygame
import pytest

from driftrock import __version__, cli
from driftrock.app import Game
from driftrock.scores import Entry, ScoreBoard, default_path


@pytest.fixture
def launched(monkeypatch):
    seen = []

    def fake_run(self):
        seen.append(self.options)
        return 0

    monkeypatch.setattr(Game, "run", fake_run)
    return seen


def test_version(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--version"])
    assert stop.value.code == 0
    assert capsys.readouterr().out.strip() == f"driftrock {__version__}"


def test_help_lists_the_commands(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    for command in ("play", "demo", "simulate", "scores"):
        assert command in out


def test_no_command_opens_the_game(launched):
    assert cli.main([]) == 0
    [options] = launched
    assert (options.width, options.height) == (960, 720)
    assert options.sound and not options.demo and not options.fullscreen
    assert options.rules.lives == 3
    assert options.frames is None


def test_options_without_a_command_go_to_play(launched):
    assert cli.main(["--mute", "--size", "1280x800"]) == 0
    assert launched[0].sound is False
    assert (launched[0].width, launched[0].height) == (1280, 800)


def test_play_options_reach_the_game(launched, tmp_path):
    arguments = [
        "play", "--size", "800 × 600", "--fullscreen", "--seed", "9", "--lives", "5",
        "--wave", "2", "--waves", "4", "--scores-file", str(tmp_path / "s.json"), "--frames", "10",
    ]
    assert cli.main(arguments) == 0
    [options] = launched
    assert (options.width, options.height) == (800, 600)
    assert options.fullscreen
    assert options.seed == 9
    assert (options.rules.lives, options.rules.start_wave, options.rules.waves) == (5, 2, 4)
    assert options.scores_path == tmp_path / "s.json"
    assert options.frames == 10


def test_demo_runs_the_autopilot(launched):
    assert cli.main(["demo", "--mute"]) == 0
    assert launched[0].demo


@pytest.mark.parametrize(
    "arguments, message",
    [
        (["play", "--size", "big"], "expected WIDTHxHEIGHT"),
        (["play", "--size", "100x100"], "smallest window is 480x360"),
        (["play", "--size", "9000x9000"], "largest window is 7680x4320"),
        (["play", "--lives", "0"], "between 1 and 9"),
        (["play", "--lives", "many"], "whole number"),
        (["play", "--wave", "5", "--waves", "3"], "comes before the starting wave"),
        (["simulate", "--seconds", "0"], "more than 0"),
        (["simulate", "--seconds", "soon"], "number of seconds"),
        (["scores", "--limit", "0"], "between 1 and 100"),
        (["fly"], "invalid choice"),
    ],
)
def test_bad_arguments_are_explained(arguments, message, capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(arguments)
    assert stop.value.code == 2
    assert message in capsys.readouterr().err


def test_a_window_that_cannot_open_is_reported(monkeypatch, capsys):
    def broken(self):
        raise pygame.error("no available video device")

    monkeypatch.setattr(Game, "run", broken)
    assert cli.main(["play"]) == 1
    assert "could not start the game: no available video device" in capsys.readouterr().err


def test_simulate_prints_a_summary(capsys):
    assert cli.main(["simulate", "--seed", "4", "--seconds", "300", "--waves", "1"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Seed        4\n")
    assert "Result      won after" in out
    assert "Score       2,080" in out


def test_simulate_as_json(capsys):
    assert cli.main(["simulate", "--seed", "1", "--seconds", "5", "--json", "--size", "640x480"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["seed"] == 1
    assert data["steps"] == 300
    assert data["outcome"] == "time limit"


def test_simulate_picks_and_shows_a_seed(capsys):
    assert cli.main(["simulate", "--seconds", "1"]) == 0
    first_line = capsys.readouterr().out.splitlines()[0]
    assert first_line.startswith("Seed")
    assert first_line.split()[1].isdigit()


def test_scores_when_there_are_none(capsys):
    assert cli.main(["scores"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("No scores yet.")
    assert str(default_path()) in out


def fill(path):
    board = ScoreBoard(path)
    board.add(Entry(score=12340, wave=5, date="2026-12-03", seconds=252))
    board.add(Entry(score=870, wave=1, date="2026-12-04", seconds=41.2))
    board.save()


def test_scores_table(capsys):
    fill(default_path())
    assert cli.main(["scores"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "  #      Score  Wave     Time  Date",
        "  1     12,340     5     4:12  2026-12-03",
        "  2        870     1     0:41  2026-12-04",
    ]


def test_scores_limit_and_custom_file(tmp_path, capsys):
    path = tmp_path / "elsewhere.json"
    fill(path)
    assert cli.main(["scores", "--scores-file", str(path), "--limit", "1"]) == 0
    assert len(capsys.readouterr().out.splitlines()) == 2


def test_scores_as_json(capsys):
    fill(default_path())
    assert cli.main(["scores", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["file"] == str(default_path())
    assert [row["score"] for row in data["scores"]] == [12340, 870]


def test_scores_warn_about_a_broken_file(capsys):
    path = default_path()
    path.parent.mkdir(parents=True)
    path.write_text("garbage", encoding="utf-8")
    assert cli.main(["scores"]) == 0
    captured = capsys.readouterr()
    assert "not valid JSON" in captured.err
    assert captured.out.startswith("No scores yet.")


def test_running_as_a_module(tmp_path):
    environment = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    finished = subprocess.run(
        [sys.executable, "-m", "driftrock", "--version"], capture_output=True, text=True, env=environment
    )
    assert finished.returncode == 0
    assert finished.stdout.strip() == f"driftrock {__version__}"


def test_the_game_window_runs_headless(tmp_path):
    environment = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    finished = subprocess.run(
        [sys.executable, "-m", "driftrock", "play", "--frames", "120", "--seed", "3", "--size", "640x480"],
        capture_output=True,
        text=True,
        env=environment,
        timeout=60,
    )
    assert finished.returncode == 0, finished.stderr
    assert finished.stdout == ""
