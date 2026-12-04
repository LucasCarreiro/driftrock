from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path
from typing import Callable, Sequence

from . import __version__
from .rules import Rules
from .scores import ScoreBoard, default_path
from .simulation import clock, describe, simulate

COMMANDS = ("play", "demo", "simulate", "scores")
SMALLEST_WINDOW = (480, 360)
LARGEST_WINDOW = (7680, 4320)
SIZE_PATTERN = re.compile(r"\s*(\d+)\s*[xX×]\s*(\d+)\s*")


def window_size(text: str) -> tuple[int, int]:
    match = SIZE_PATTERN.fullmatch(text)
    if match is None:
        raise argparse.ArgumentTypeError(f"expected WIDTHxHEIGHT, such as 1280x800, not {text!r}")
    width, height = int(match.group(1)), int(match.group(2))
    if width < SMALLEST_WINDOW[0] or height < SMALLEST_WINDOW[1]:
        raise argparse.ArgumentTypeError("the smallest window is {}x{}".format(*SMALLEST_WINDOW))
    if width > LARGEST_WINDOW[0] or height > LARGEST_WINDOW[1]:
        raise argparse.ArgumentTypeError("the largest window is {}x{}".format(*LARGEST_WINDOW))
    return width, height


def whole_number(low: int, high: int) -> Callable[[str], int]:
    def parse(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"expected a whole number, not {text!r}") from None
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"must be between {low} and {high}, not {value}")
        return value

    return parse


def duration(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a number of seconds, not {text!r}") from None
    if not 0 < value <= 3600:
        raise argparse.ArgumentTypeError("must be more than 0 and at most 3600 seconds")
    return value


def _rule_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("game rules")
    group.add_argument("--lives", type=whole_number(1, 9), default=3, help="ships at the start (1-9, default 3)")
    group.add_argument(
        "--wave", type=whole_number(1, 99), default=1, help="wave to start on; later waves have more and faster rocks"
    )
    group.add_argument(
        "--waves",
        type=whole_number(0, 99),
        default=0,
        help="win after clearing this wave (default 0: endless)",
    )


def _window_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("window")
    group.add_argument("--size", type=window_size, default=(960, 720), metavar="WxH", help="window size (default 960x720)")
    group.add_argument("--fullscreen", action="store_true", help="fill the screen, scaling the playfield")
    group.add_argument("--mute", action="store_true", help="start without sound (press M in the game to toggle)")
    group.add_argument("--seed", type=int, help="random seed for repeatable rock layouts")
    group.add_argument("--frames", type=whole_number(1, 10_000_000), help=argparse.SUPPRESS)


def _scores_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--scores-file",
        type=Path,
        metavar="PATH",
        help="high score file (default: $DRIFTROCK_HOME/scores.json or your user data folder)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="driftrock",
        description="A vector-style arcade shooter: steer a drifting ship and blast rocks into smaller rocks.",
        epilog="Without a command, driftrock opens the game window (the play command).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    play = commands.add_parser("play", help="open the game window (default)", description="Open the game window.")
    _window_options(play)
    _rule_options(play)
    _scores_option(play)
    play.set_defaults(handler=run_play)

    demo = commands.add_parser(
        "demo", help="watch the autopilot play in a window", description="Watch the autopilot play, wave after wave."
    )
    _window_options(demo)
    _rule_options(demo)
    demo.set_defaults(handler=run_demo)

    sim = commands.add_parser(
        "simulate",
        help="let the autopilot play without a window and print a summary",
        description="Let the autopilot play a game without opening a window and print how it went.",
    )
    sim.add_argument(
        "--seconds", type=duration, default=120.0, help="longest game time to simulate (default 120, at most 3600)"
    )
    sim.add_argument("--seed", type=int, help="random seed (a random one is picked and shown when left out)")
    sim.add_argument("--size", type=window_size, default=(960, 720), metavar="WxH", help="playfield size (default 960x720)")
    sim.add_argument("--json", action="store_true", help="print the summary as JSON")
    _rule_options(sim)
    sim.set_defaults(handler=run_simulate)

    scores = commands.add_parser("scores", help="show the high score table", description="Show the high score table.")
    scores.add_argument("--limit", type=whole_number(1, 100), default=10, help="how many entries to show (default 10)")
    scores.add_argument("--json", action="store_true", help="print the table as JSON")
    _scores_option(scores)
    scores.set_defaults(handler=run_scores)
    return parser


def _rules(args: argparse.Namespace) -> Rules:
    return Rules(lives=args.lives, start_wave=args.wave, waves=args.waves)


def _game_options(args: argparse.Namespace, demo: bool):
    from .app import Options

    width, height = args.size
    return Options(
        width=width,
        height=height,
        fullscreen=args.fullscreen,
        sound=not args.mute,
        seed=args.seed,
        rules=args.rules,
        scores_path=getattr(args, "scores_file", None),
        demo=demo,
        frames=args.frames,
    )


def _launch(args: argparse.Namespace, demo: bool) -> int:
    import pygame

    from .app import Game

    options = _game_options(args, demo)
    try:
        return Game(options).run()
    except pygame.error as error:
        print(f"driftrock: could not start the game: {error}", file=sys.stderr)
        return 1


def run_play(args: argparse.Namespace) -> int:
    return _launch(args, demo=False)


def run_demo(args: argparse.Namespace) -> int:
    return _launch(args, demo=True)


def run_simulate(args: argparse.Namespace) -> int:
    seed = args.seed if args.seed is not None else random.randrange(1_000_000)
    width, height = args.size
    summary = simulate(args.seconds, seed, args.rules, width, height)
    if args.json:
        print(json.dumps(summary.as_dict(), indent=2))
    else:
        print(describe(summary))
    return 0


def run_scores(args: argparse.Namespace) -> int:
    board = ScoreBoard(args.scores_file or default_path())
    if board.problem:
        print(f"driftrock: {board.problem}", file=sys.stderr)
    entries = board.entries[: args.limit]
    if args.json:
        print(json.dumps({"file": str(board.path), "scores": [entry.as_dict() for entry in entries]}, indent=2))
        return 0
    if not entries:
        print(f"No scores yet. Finished games are saved to {board.path}")
        return 0
    print(f"{'#':>3}  {'Score':>9}  {'Wave':>4}  {'Time':>7}  Date")
    for rank, entry in enumerate(entries, start=1):
        print(f"{rank:>3}  {entry.score:>9,}  {entry.wave:>4}  {clock(entry.seconds):>7}  {entry.date}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if not arguments or (arguments[0].startswith("-") and arguments[0] not in ("-h", "--help", "--version")):
        arguments.insert(0, "play")
    parser = build_parser()
    args = parser.parse_args(arguments)
    if args.command is None:
        parser.print_help()
        return 0
    if hasattr(args, "lives"):
        try:
            args.rules = _rules(args)
        except ValueError as error:
            parser.error(str(error))
    return args.handler(args)


def run() -> None:
    sys.exit(main())
