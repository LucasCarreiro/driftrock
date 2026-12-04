from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

LIMIT = 10
HOME_VARIABLE = "DRIFTROCK_HOME"


@dataclass(frozen=True)
class Entry:
    score: int
    wave: int
    date: str
    seconds: float = 0.0

    def as_dict(self) -> dict:
        return asdict(self)


def default_path() -> Path:
    override = os.environ.get(HOME_VARIABLE)
    if override:
        return Path(override).expanduser() / "scores.json"
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "driftrock" / "scores.json"


def _entry_from(row: object) -> Entry | None:
    if not isinstance(row, dict):
        return None
    try:
        score = int(row["score"])
        wave = int(row.get("wave", 1))
        seconds = float(row.get("seconds", 0.0))
    except (KeyError, TypeError, ValueError):
        return None
    if score < 0 or wave < 1 or seconds < 0:
        return None
    return Entry(score=score, wave=wave, date=str(row.get("date", "")), seconds=seconds)


class ScoreBoard:
    def __init__(self, path: Path | str, limit: int = LIMIT) -> None:
        if limit < 1:
            raise ValueError("a score table needs room for at least one entry")
        self.path = Path(path)
        self.limit = limit
        self.entries: list[Entry] = []
        self.problem: str | None = None
        self._unreadable = False
        self._load()

    def _load(self) -> None:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return
        except OSError as error:
            self.problem = f"could not read {self.path}: {error.strerror or error}"
            return
        try:
            data = json.loads(text)
        except ValueError:
            self._broken(f"{self.path} is not valid JSON; it will be kept as {self.backup_path.name}")
            return
        rows = data.get("scores") if isinstance(data, dict) else None
        if not isinstance(rows, list):
            self._broken(f"{self.path} has no score list; it will be kept as {self.backup_path.name}")
            return
        entries = [entry for entry in map(_entry_from, rows) if entry is not None]
        self.entries = sorted(entries, key=lambda entry: -entry.score)[: self.limit]

    def _broken(self, message: str) -> None:
        self.problem = message
        self._unreadable = True

    @property
    def backup_path(self) -> Path:
        return self.path.with_name(self.path.name + ".broken")

    @property
    def best(self) -> int:
        return self.entries[0].score if self.entries else 0

    def qualifies(self, score: int) -> bool:
        if score <= 0:
            return False
        return len(self.entries) < self.limit or score > self.entries[-1].score

    def add(self, entry: Entry) -> int | None:
        if not self.qualifies(entry.score):
            return None
        place = next(
            (index for index, current in enumerate(self.entries) if entry.score > current.score),
            len(self.entries),
        )
        self.entries.insert(place, entry)
        del self.entries[self.limit :]
        return place + 1

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self._unreadable and self.path.exists():
            os.replace(self.path, self.backup_path)
        self._unreadable = False
        payload = json.dumps({"scores": [entry.as_dict() for entry in self.entries]}, indent=2)
        handle, temporary = tempfile.mkstemp(dir=self.path.parent, prefix=".scores-", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as stream:
                stream.write(payload + "\n")
            os.replace(temporary, self.path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
