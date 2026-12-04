from __future__ import annotations

from dataclasses import dataclass

from .autopilot import Autopilot
from .rules import RockSize, Rules
from .world import Phase, World

STEPS_PER_SECOND = 60
STEP = 1.0 / STEPS_PER_SECOND


@dataclass(frozen=True)
class Summary:
    seed: int
    limit: float
    steps: int
    outcome: str
    score: int
    wave: int
    lives: int
    played: float
    shots_fired: int
    shots_hit: int
    ships_lost: int
    jumps: int
    rocks: dict[str, int]

    @property
    def accuracy(self) -> float:
        return self.shots_hit / self.shots_fired if self.shots_fired else 0.0

    @property
    def rocks_destroyed(self) -> int:
        return sum(self.rocks.values())

    def as_dict(self) -> dict:
        return {
            "seed": self.seed,
            "limit_seconds": self.limit,
            "steps": self.steps,
            "outcome": self.outcome,
            "score": self.score,
            "wave": self.wave,
            "lives": self.lives,
            "played_seconds": round(self.played, 2),
            "shots_fired": self.shots_fired,
            "shots_hit": self.shots_hit,
            "accuracy": round(self.accuracy, 4),
            "ships_lost": self.ships_lost,
            "jumps": self.jumps,
            "rocks": dict(self.rocks),
            "rocks_destroyed": self.rocks_destroyed,
        }


def simulate(
    seconds: float,
    seed: int,
    rules: Rules | None = None,
    width: int = 960,
    height: int = 720,
    pilot: Autopilot | None = None,
) -> Summary:
    if seconds <= 0:
        raise ValueError("the simulation must last longer than zero seconds")
    world = World(width, height, rules, seed=seed)
    pilot = pilot or Autopilot()
    limit = int(round(seconds * STEPS_PER_SECOND))
    steps = 0
    while steps < limit and not world.is_over:
        world.step(STEP, pilot.decide(world))
        steps += 1
    if world.phase is Phase.WON:
        outcome = "won"
    elif world.phase is Phase.GAME_OVER:
        outcome = "game over"
    else:
        outcome = "time limit"
    stats = world.stats
    return Summary(
        seed=seed,
        limit=seconds,
        steps=steps,
        outcome=outcome,
        score=world.score,
        wave=world.wave,
        lives=world.lives,
        played=stats.time,
        shots_fired=stats.shots_fired,
        shots_hit=stats.shots_hit,
        ships_lost=stats.ships_lost,
        jumps=stats.jumps,
        rocks={size.label: stats.rocks[size] for size in sorted(RockSize, reverse=True)},
    )


def clock(seconds: float) -> str:
    whole = int(round(seconds))
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def describe(summary: Summary) -> str:
    if summary.outcome == "won":
        result = f"won after {clock(summary.played)}"
    elif summary.outcome == "game over":
        result = f"game over after {clock(summary.played)}"
    else:
        result = f"still flying when the {clock(summary.limit)} limit ran out"
    breakdown = " · ".join(f"{name} {count}" for name, count in summary.rocks.items())
    rows = [
        ("Seed", str(summary.seed)),
        ("Result", result),
        ("Score", f"{summary.score:,}"),
        ("Wave", str(summary.wave)),
        ("Ships left", str(summary.lives)),
        ("Rocks", f"{summary.rocks_destroyed:,} destroyed ({breakdown})"),
        ("Shots", f"{summary.shots_fired:,} fired · {summary.accuracy:.1%} hit"),
        ("Hyperspace", f"{summary.jumps} {'jump' if summary.jumps == 1 else 'jumps'}"),
    ]
    width = max(len(label) for label, _ in rows)
    return "\n".join(f"{label.ljust(width)}  {value}" for label, value in rows)
