# SPDX-License-Identifier: AGPL-3.0-or-later
"""Command-line interface. Results go to stdout, problems to stderr."""

import argparse
import json
import logging
import sys
from dataclasses import asdict

from lampyris import __version__, core, watch
from lampyris.state import Store, process_start
from lampyris.watch import gnome

EXIT_OK = 0
EXIT_ERROR = 1  # at least one screen failed; the others were handled
EXIT_USAGE = 2
EXIT_NO_SCREEN = 3

STATUS_SCHEMA = 1  # raised only on an incompatible change of `status --json`


def _ratio(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    if not 0 < value < 1:
        raise argparse.ArgumentTypeError(f"must be between 0 and 1 (exclusive): {text}")
    return value


def _delay(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number of seconds: {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1: {text}")
    return value


def _add_ratio(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--ratio",
        type=_ratio,
        default=core.RATIO,
        help=f"fraction of the current brightness to keep (default: {core.RATIO})",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lampyris",
        description="Dim the screens when the user is idle and restore them on activity.",
    )
    parser.add_argument("--version", action="version", version=f"lampyris {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    _add_ratio(commands.add_parser("dim", help="lower the brightness of every screen"))
    commands.add_parser("restore", help="bring back the brightness saved by dim")
    status = commands.add_parser("status", help="show every screen and its saved brightness")
    status.add_argument("--json", action="store_true", help="machine-readable output")
    watcher = commands.add_parser(
        "watch", help="run dim and restore by itself, following the desktop's idle state"
    )
    watcher.add_argument(
        "--backend",
        required=True,
        choices=["gnome"],
        help="where inactivity is read from: gnome (Mutter, needs python3-gi)",
    )
    watcher.add_argument(
        "--delay",
        type=_delay,
        default=watch.DELAY,
        help=f"seconds of inactivity before dimming (default: {watch.DELAY})",
    )
    _add_ratio(watcher)
    return parser


def _finish(report: core.Report) -> int:
    for line in report.lines:
        print(line)
    for error in report.errors:
        print(f"lampyris: {error}", file=sys.stderr)
    return EXIT_ERROR if report.errors else EXIT_OK


def _print_status(screens: list[core.ScreenStatus], report: core.Report, as_json: bool) -> None:
    if as_json:
        data = {"schema": STATUS_SCHEMA, "screens": [asdict(s) for s in screens]}
        print(json.dumps(data, indent=2))
        return
    for line in report.lines:
        print(line)
    for s in screens:
        current = f"{s.current}/{s.maximum}" if s.current is not None else "unreadable"
        dimmed = f", dimmed (saved {s.saved})" if s.dimmed else ""
        print(f"{s.name} [{s.backend}]: {current}{dimmed}")


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(format="lampyris: %(message)s", level=logging.WARNING)
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help(sys.stderr)
        return EXIT_USAGE
    if args.command == "watch":
        logging.getLogger().setLevel(logging.INFO)
        try:
            return gnome.run(args.delay, args.ratio)
        except gnome.GiMissing as exc:
            print(f"lampyris: {exc}", file=sys.stderr)
            return EXIT_ERROR

    store = Store()
    try:
        if args.command == "dim":
            report = core.dim(store, process_start(), args.ratio)
        elif args.command == "restore":
            report = core.restore(store, process_start())
        else:
            screens, report = core.status(store)
            _print_status(screens, report, args.json)
            report.lines.clear()
    except core.NoScreens as exc:
        print(f"lampyris: {exc}", file=sys.stderr)
        return EXIT_NO_SCREEN
    if report.superseded:
        print("lampyris: a later command was already applied, nothing to do", file=sys.stderr)
    return _finish(report)
