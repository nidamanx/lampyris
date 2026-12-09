# SPDX-License-Identifier: AGPL-3.0-or-later
"""Command-line interface. Results go to stdout, problems to stderr."""

import argparse
import json
import logging
import sys
from dataclasses import asdict, replace

from lampyris import __version__, config, core
from lampyris.state import Store, process_start
from lampyris.watch import gnome

EXIT_OK = 0
EXIT_ERROR = 1  # at least one screen failed; the others were handled
EXIT_USAGE = 2
EXIT_NO_SCREEN = 3

STATUS_SCHEMA = 1  # raised only on an incompatible change of `status --json`


def _argument(parse):
    def convert(text: str) -> int:
        try:
            number = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"not a whole number: {text!r}") from None
        try:
            return parse(number)
        except ValueError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from None

    return convert


def _add_level(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--level",
        type=_argument(config.parse_level),
        metavar="PERCENT",
        help="brightness while dimmed, %% of each screen's maximum "
        f"(default: the settings file, else {config.LEVEL})",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lampyris",
        description="Dim the screens when the user is idle and restore them on activity.",
    )
    parser.add_argument("--version", action="version", version=f"lampyris {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")

    _add_level(commands.add_parser("dim", help="lower the brightness of every screen"))
    commands.add_parser("restore", help="bring back the brightness saved by dim")
    commands.add_parser("off", help="stop dimming until lampyris on, restoring dimmed screens now")
    commands.add_parser("on", help="dim the screens again when idle")
    status = commands.add_parser(
        "status", help="show every screen, its saved brightness and the settings"
    )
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
        type=_argument(config.parse_delay),
        metavar="SECONDS",
        help="seconds of inactivity before dimming "
        f"(default: the settings file, else {config.DELAY})",
    )
    _add_level(watcher)
    settings = commands.add_parser(
        "config", help="show the settings file, or change it with --delay and --level"
    )
    settings.add_argument(
        "--delay",
        type=_argument(config.parse_delay),
        metavar="SECONDS",
        help=f"seconds of inactivity before dimming (1-{config.MAX_DELAY})",
    )
    settings.add_argument(
        "--level",
        type=_argument(config.parse_level),
        metavar="PERCENT",
        help="brightness while dimmed, %% of each screen's maximum (1-100)",
    )
    settings.add_argument("--json", action="store_true", help="machine-readable output")
    return parser


def _finish(report: core.Report) -> int:
    for line in report.lines:
        print(line)
    for error in report.errors:
        print(f"lampyris: {error}", file=sys.stderr)
    return EXIT_ERROR if report.errors else EXIT_OK


def _print_status(
    screens: list[core.ScreenStatus],
    report: core.Report,
    settings: config.Config,
    enabled: bool,
    as_json: bool,
) -> None:
    if as_json:
        data = {
            "schema": STATUS_SCHEMA,
            "enabled": enabled,
            "settings": asdict(settings),
            "screens": [asdict(s) for s in screens],
        }
        print(json.dumps(data, indent=2))
        return
    for line in report.lines:
        print(line)
    for s in screens:
        current = f"{s.current}/{s.maximum}" if s.current is not None else "unreadable"
        dimmed = f", dimmed (saved {s.saved})" if s.dimmed else ""
        print(f"{s.name} [{s.backend}]: {current}{dimmed}")
    print(f"settings: {config.describe(settings)}")
    print("dimming: on" if enabled else "dimming: off (lampyris on turns it back on)")


def _config(args: argparse.Namespace) -> int:
    current = config.load()
    changes = {key: getattr(args, key) for key in ("delay", "level")}
    changes = {key: value for key, value in changes.items() if value is not None}
    settings = replace(current, **changes)
    if changes:
        try:
            file = config.save(settings)
        except OSError as exc:
            print(f"lampyris: cannot write the settings file: {exc}", file=sys.stderr)
            return EXIT_ERROR
    if args.json:
        print(json.dumps(asdict(settings), indent=2))
    elif changes:
        print(f"saved to {file}: {config.describe(settings)}")
    else:
        print(config.render(settings), end="")
    if settings.delay != current.delay:
        _apply_delay()
    return EXIT_OK


def _apply_delay() -> None:
    # Notices, not results: stderr keeps --json output clean
    sys.stdout.flush()
    restarted = gnome.restart_service()
    if restarted:
        message = f"restarted {gnome.SERVICE} for the new delay"
    elif restarted is False:
        message = f"could not restart {gnome.SERVICE}: systemctl --user status {gnome.SERVICE}"
    else:
        message = (
            "delay is read when idle watching starts: on GNOME "
            f"systemctl --user restart {gnome.SERVICE}; with lampyris-xss-lock or "
            "lampyris-swayidle at the next login"
        )
    print(f"lampyris: {message}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(format="lampyris: %(message)s", level=logging.WARNING)
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help(sys.stderr)
        return EXIT_USAGE
    if args.command == "config":
        return _config(args)
    if args.command == "watch":
        logging.getLogger().setLevel(logging.INFO)
        settings = config.load()
        delay = args.delay if args.delay is not None else settings.delay
        try:
            # Without --level each dim reads the file itself: a change applies at once
            return gnome.run(delay, args.level)
        except gnome.GiMissing as exc:
            print(f"lampyris: {exc}", file=sys.stderr)
            return EXIT_ERROR

    store = Store()
    try:
        if args.command == "dim":
            level = args.level if args.level is not None else config.load().level
            report = core.dim(store, process_start(), level)
        elif args.command == "restore":
            report = core.restore(store, process_start())
        elif args.command == "off":
            report = core.turn_off(store, process_start())
        elif args.command == "on":
            report = core.turn_on(store, process_start())
        else:
            screens, report = core.status(store)
            _print_status(screens, report, config.load(), not store.is_off(), args.json)
            report.lines.clear()
    except core.NoScreens as exc:
        print(f"lampyris: {exc}", file=sys.stderr)
        return EXIT_NO_SCREEN
    if report.superseded:
        print("lampyris: a later command was already applied, nothing to do", file=sys.stderr)
    return _finish(report)
