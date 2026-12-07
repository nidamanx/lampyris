# SPDX-License-Identifier: AGPL-3.0-or-later
"""Command-line interface."""

import argparse

from lampyris import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lampyris",
        description="Dim the screens when the user is idle and restore them on activity.",
    )
    parser.add_argument("--version", action="version", version=f"lampyris {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
