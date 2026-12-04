import json
import sys
from pathlib import Path

import pytest

from driftrock.scores import Entry, ScoreBoard, default_path


def entry(score, wave=1, day="2026-12-01", seconds=60.0):
    return Entry(score=score, wave=wave, date=day, seconds=seconds)


def test_the_home_variable_decides_where_scores_live(tmp_path, monkeypatch):
    monkeypatch.setenv("DRIFTROCK_HOME", str(tmp_path / "custom"))
    assert default_path() == tmp_path / "custom" / "scores.json"


def test_linux_uses_the_xdg_data_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("DRIFTROCK_HOME")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert default_path() == tmp_path / "data" / "driftrock" / "scores.json"
    monkeypatch.delenv("XDG_DATA_HOME")
    assert default_path() == Path.home() / ".local" / "share" / "driftrock" / "scores.json"


def test_windows_and_macos_folders(tmp_path, monkeypatch):
    monkeypatch.delenv("DRIFTROCK_HOME")
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    assert default_path() == tmp_path / "roaming" / "driftrock" / "scores.json"
    monkeypatch.setattr(sys, "platform", "darwin")
    assert default_path() == Path.home() / "Library" / "Application Support" / "driftrock" / "scores.json"


def test_a_missing_file_is_an_empty_table(tmp_path):
    board = ScoreBoard(tmp_path / "scores.json")
    assert board.entries == []
    assert board.best == 0
    assert board.problem is None


def test_scores_are_ranked_from_best_to_worst(tmp_path):
    board = ScoreBoard(tmp_path / "scores.json")
    assert board.add(entry(500)) == 1
    assert board.add(entry(900)) == 1
    assert board.add(entry(700)) == 2
    assert [item.score for item in board.entries] == [900, 700, 500]
    assert board.best == 900


def test_a_tie_goes_below_the_older_score(tmp_path):
    board = ScoreBoard(tmp_path / "scores.json")
    board.add(entry(500, day="2026-11-01"))
    assert board.add(entry(500, day="2026-12-01")) == 2
    assert board.entries[0].date == "2026-11-01"


def test_a_full_table_only_takes_better_scores(tmp_path):
    board = ScoreBoard(tmp_path / "scores.json", limit=3)
    for score in (300, 200, 100):
        board.add(entry(score))
    assert not board.qualifies(100)
    assert board.add(entry(50)) is None
    assert board.add(entry(150)) == 3
    assert [item.score for item in board.entries] == [300, 200, 150]


def test_zero_never_makes_the_table(tmp_path):
    board = ScoreBoard(tmp_path / "scores.json")
    assert board.add(entry(0)) is None
    assert board.entries == []


def test_scores_survive_a_round_trip(tmp_path):
    path = tmp_path / "deep" / "folder" / "scores.json"
    board = ScoreBoard(path)
    board.add(entry(1200, wave=3, seconds=95.5))
    board.save()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == {"scores": [{"score": 1200, "wave": 3, "date": "2026-12-01", "seconds": 95.5}]}
    assert ScoreBoard(path).entries == board.entries
    assert [item.name for item in path.parent.iterdir()] == ["scores.json"]


def test_a_broken_file_is_kept_aside_instead_of_overwritten(tmp_path):
    path = tmp_path / "scores.json"
    path.write_text("{not json", encoding="utf-8")
    board = ScoreBoard(path)
    assert board.entries == []
    assert "not valid JSON" in board.problem
    assert "scores.json.broken" in board.problem
    board.add(entry(300))
    board.save()
    assert (tmp_path / "scores.json.broken").read_text(encoding="utf-8") == "{not json"
    assert ScoreBoard(path).best == 300
    board.add(entry(400))
    board.save()
    assert (tmp_path / "scores.json.broken").read_text(encoding="utf-8") == "{not json"


def test_a_file_without_a_score_list_is_reported(tmp_path):
    path = tmp_path / "scores.json"
    path.write_text('{"scores": 5}', encoding="utf-8")
    assert "no score list" in ScoreBoard(path).problem
    path.write_text("[1, 2]", encoding="utf-8")
    assert "no score list" in ScoreBoard(path).problem


def test_bad_rows_are_skipped(tmp_path):
    path = tmp_path / "scores.json"
    rows = [
        {"score": 100, "wave": 2, "date": "2026-12-01", "seconds": 10},
        {"score": -5},
        {"wave": 3},
        {"score": "lots"},
        {"score": 50, "wave": 0},
        {"score": 70, "seconds": -1},
        "nonsense",
        {"score": "80"},
    ]
    path.write_text(json.dumps({"scores": rows}), encoding="utf-8")
    board = ScoreBoard(path)
    assert [item.score for item in board.entries] == [100, 80]
    assert board.entries[1].wave == 1
    assert board.problem is None


def test_long_files_are_trimmed_to_the_limit(tmp_path):
    path = tmp_path / "scores.json"
    path.write_text(json.dumps({"scores": [{"score": value} for value in range(1, 30)]}), encoding="utf-8")
    board = ScoreBoard(path, limit=5)
    assert [item.score for item in board.entries] == [29, 28, 27, 26, 25]


def test_an_unreadable_path_is_reported(tmp_path):
    folder = tmp_path / "scores.json"
    folder.mkdir()
    board = ScoreBoard(folder)
    assert board.problem.startswith("could not read")


def test_the_limit_must_be_positive(tmp_path):
    with pytest.raises(ValueError):
        ScoreBoard(tmp_path / "scores.json", limit=0)
